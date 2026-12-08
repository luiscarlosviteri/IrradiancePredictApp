"""Fase 6 (Despliegue): kriging en segundo plano, descargas y publicación por slug."""
from __future__ import annotations

import shutil

from flask import Blueprint, abort, render_template, send_file
from sqlalchemy import select

from ..auth_jwt import current_email
from ..extensions import db
from ..models import Deployment, Grid, Job, ModelRun, Shape
from ..jobs.tasks import task_kriging
from ..security import admin_required, new_slug
from ..services import log_action
from ..services.deployment import create_deployments
from ._common import fail, get_project, json_body, ok, storage_for, submit_job

bp = Blueprint("deploy", __name__, url_prefix="/projects/<int:pid>/despliegue")
FORMATS = {"png": "png_path", "tif3857": "tif3857_path", "tif4326": "tif4326_path", "kmz": "kmz_path"}
VARIOGRAMS = ("spherical", "exponential", "gaussian", "linear")


def _deployment_or_404(pid: int, did: int) -> Deployment:
    dep = db.session.get(Deployment, did)
    if dep is None or dep.project_id != pid:
        abort(404)
    return dep


def _active(pid: int, model):
    return db.session.execute(select(model).where(model.project_id == pid,
                                                  model.is_active.is_(True))).scalars().first()


@bp.get("")
@admin_required
def page(pid: int):
    project = get_project(pid)
    selected = db.session.get(ModelRun, project.selected_model_id) if project.selected_model_id else None
    deps = db.session.execute(select(Deployment).where(Deployment.project_id == pid)
                              .order_by(Deployment.id.desc())).scalars().all()
    jobs = db.session.execute(select(Job).where(Job.project_id == pid, Job.kind == "kriging")
                              .order_by(Job.id.desc()).limit(5)).scalars().all()
    return render_template("deploy/fase6_despliegue.html", project=project, selected=selected,
                           deployments=deps, jobs=jobs, grid=_active(pid, Grid),
                           shape=_active(pid, Shape), variograms=VARIOGRAMS)


@bp.post("/kriging")
@admin_required
def kriging(pid: int):
    project = get_project(pid)
    body = json_body()
    if project.selected_model_id is None:
        return fail("Seleccione primero un modelo en Evaluación")
    model = db.session.get(ModelRun, project.selected_model_id)
    if model is None or not model.model_path:
        return fail("El modelo seleccionado no tiene archivo entrenado")
    if _active(pid, Shape) is None or _active(pid, Grid) is None:
        return fail("Se requieren un shape y una malla activos")
    sources = [s for s in body.get("sources", ["predicted"]) if s in ("predicted", "original")]
    if not sources:
        return fail("Seleccione al menos una capa: predicho u original")
    variogram = body.get("variogram_model", "spherical")
    if variogram not in VARIOGRAMS:
        return fail("Modelo de variograma no válido")
    nlags = max(5, min(int(body.get("nlags", 450)), 1000))
    block = max(500, min(int(body.get("block_size", 5000)), 50_000))
    try:
        deps = create_deployments(db.session, project, model, sources, variogram, nlags, block,
                                  current_email())
        db.session.flush()
        ids = [d.id for d in deps]
        job = submit_job(project, "kriging", {"sources": sources, "variogram_model": variogram,
                                              "nlags": nlags, "block_size": block},
                         task_kriging, {"deployment_ids": ids})
        for d in deps:
            d.job_id = job.id
        db.session.commit()
    except ValueError as exc:
        db.session.rollback()
        return fail(str(exc))
    return ok(job_id=job.id, deployment_ids=ids), 202


@bp.get("/<int:did>/download/<fmt>")
@admin_required
def download(pid: int, did: int, fmt: str):
    if fmt not in FORMATS:
        abort(404)
    dep = _deployment_or_404(pid, did)
    rel = getattr(dep, FORMATS[fmt])
    if dep.status != "done" or not rel:
        abort(404)
    storage = storage_for(dep.project)
    slug = f"{dep.project.name.replace(' ', '_')}_{dep.source}.{rel.rsplit('.', 1)[-1]}"
    return send_file(storage.abs(rel), as_attachment=True, download_name=slug)


@bp.post("/<int:did>/publish")
@admin_required
def publish(pid: int, did: int):
    project = get_project(pid)
    dep = _deployment_or_404(pid, did)
    if dep.status != "done":
        return fail("El mapa aún no está listo para publicar")
    body = json_body()
    dep.title = (body.get("title") or dep.title or project.name)[:150]
    dep.description = body.get("description", dep.description or "")
    if not dep.slug:
        dep.slug = new_slug()
    dep.published = True
    from datetime import datetime, timezone

    dep.published_at = datetime.now(timezone.utc).replace(tzinfo=None)
    log_action(db.session, project, current_email(), "publicar_mapa", dep.slug)
    db.session.commit()
    return ok(url=f"/p/{dep.slug}", slug=dep.slug)


@bp.post("/<int:did>/unpublish")
@admin_required
def unpublish(pid: int, did: int):
    project = get_project(pid)
    dep = _deployment_or_404(pid, did)
    dep.published = False
    log_action(db.session, project, current_email(), "despublicar_mapa", dep.slug or "")
    db.session.commit()
    return ok()


@bp.post("/<int:did>/delete")
@admin_required
def delete(pid: int, did: int):
    project = get_project(pid)
    dep = _deployment_or_404(pid, did)
    if dep.status == "running":
        return fail("No se puede borrar mientras el kriging se ejecuta")
    shutil.rmtree(storage_for(project).path("kriging", str(dep.id)), ignore_errors=True)
    db.session.delete(dep)
    db.session.commit()
    return ok()
