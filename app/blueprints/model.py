"""Fase 4 (Modelado): manual (síncrono), búsqueda aleatoria (job), importación y reentrenos."""
from __future__ import annotations

from pathlib import Path

from flask import Blueprint, render_template, request
from sqlalchemy import select

from ..auth_jwt import current_email
from ..extensions import db
from ..ml.estimators import PARAM_USAGE
from ..ml.search import DEFAULT_GRIDS
from ..models import Job, ModelRun, Preparation
from ..security import admin_required
from ..services.prep_service import active_preparation
from ..services.training import delete_model, import_search_results, retrain, train_manual
from ._common import (fail, get_project, json_body, job_dict, model_dict, ok, save_upload_tmp,
                      storage_for, submit_job)
from ..jobs.tasks import task_search

bp = Blueprint("model", __name__, url_prefix="/projects/<int:pid>/modelado")
SCALERS = ["standard", "minmax", "normalizer"]


def _email():
    return current_email()


@bp.get("")
@admin_required
def page(pid: int):
    project = get_project(pid)
    runs = db.session.execute(select(ModelRun).where(ModelRun.project_id == pid)
                              .order_by(ModelRun.id.desc())).scalars().all()
    preps = db.session.execute(select(Preparation).where(Preparation.project_id == pid)
                               .order_by(Preparation.version.desc())).scalars().all()
    jobs = db.session.execute(select(Job).where(Job.project_id == pid, Job.kind == "search")
                              .order_by(Job.id.desc()).limit(5)).scalars().all()
    return render_template("model/fase4_modelado.html", project=project, runs=runs, preps=preps,
                           active_prep=active_preparation(db.session, pid), jobs=jobs,
                           scalers=SCALERS, kernels=sorted(DEFAULT_GRIDS), param_usage=PARAM_USAGE)


@bp.post("/manual")
@admin_required
def manual(pid: int):
    project = get_project(pid)
    body = json_body()
    prep = db.session.get(Preparation, int(body.get("preparation_id", 0)))
    if prep is None or prep.project_id != pid:
        return fail("Preparación no encontrada", 404)
    kernel = str(body.get("kernel", "")).strip()
    scaler = str(body.get("scaler_name", "none"))
    params = {}
    for key in ("C", "gamma", "coef0", "degree", "epsilon"):
        if key in body and body[key] not in (None, ""):
            params[key] = body[key] if key == "gamma" and str(body[key]) == "auto" else float(body[key])
    if "degree" in params:
        params["degree"] = int(params["degree"])
    try:
        run = train_manual(db.session, storage_for(project), project, prep, scaler, kernel, params,
                           origin="manual", user_email=_email())
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return fail(str(exc))
    except Exception as exc:  # error numérico del ajuste: se informa sin tumbar la app
        db.session.rollback()
        return fail(f"No se pudo entrenar el modelo: {exc}")
    return ok(model=model_dict(run))


@bp.post("/search")
@admin_required
def search(pid: int):
    project = get_project(pid)
    body = json_body()
    prep = db.session.get(Preparation, int(body.get("preparation_id", 0)))
    if prep is None or prep.project_id != pid:
        return fail("Preparación no encontrada", 404)
    scalers = [s for s in body.get("scalers", []) if s in SCALERS]
    kernels = [k for k in body.get("kernels", []) if k in DEFAULT_GRIDS]
    if not scalers or not kernels:
        return fail("Seleccione al menos un escalador y un kernel")
    n_iter = max(1, min(int(body.get("n_iter", 10)), 100))
    cv = max(2, min(int(body.get("cv", 5)), 10))
    params = {"scalers": scalers, "kernels": kernels, "n_iter": n_iter, "cv": cv, "prep_id": prep.id}
    job = submit_job(project, "search", params, task_search,
                     {"prep_id": prep.id, "scalers": scalers, "kernels": kernels, "n_iter": n_iter, "cv": cv})
    return ok(job_id=job.id), 202


@bp.post("/import")
@admin_required
def import_csv(pid: int):
    project = get_project(pid)
    f = request.files.get("file")
    if f is None or not f.filename:
        return fail("Seleccione el archivo regresor_search.csv")
    tmp = save_upload_tmp(f, ".csv")
    try:
        runs = import_search_results(db.session, storage_for(project), project, active_preparation(db.session, pid),
                                     tmp, _email())
        db.session.commit()
    except (ValueError, KeyError) as exc:
        db.session.rollback()
        return fail(f"No se pudo importar el CSV: {exc}")
    finally:
        tmp.unlink(missing_ok=True)
    return ok(rows=[model_dict(r) for r in runs])


@bp.post("/<int:mid>/retrain")
@admin_required
def retrain_model(pid: int, mid: int):
    project = get_project(pid)
    run = db.session.get(ModelRun, mid)
    prep = active_preparation(db.session, pid)
    if run is None or run.project_id != pid:
        return fail("Modelo no encontrado", 404)
    if prep is None:
        return fail("Cree una preparación antes de reentrenar")
    try:
        retrain(db.session, storage_for(project), project, run, prep)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        return fail(f"No se pudo reentrenar: {exc}")
    return ok(model=model_dict(run))


@bp.post("/<int:mid>/delete")
@admin_required
def delete(pid: int, mid: int):
    project = get_project(pid)
    run = db.session.get(ModelRun, mid)
    if run is None or run.project_id != pid:
        return fail("Modelo no encontrado", 404)
    delete_model(db.session, storage_for(project), project, run)
    db.session.commit()
    return ok()
