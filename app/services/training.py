"""Fase 4: entrenamiento manual, importación de búsquedas previas, reentrenos y selección del modelo."""
from __future__ import annotations

import json
import time

import joblib
import numpy as np
import sklearn
from sklearn.metrics import r2_score

from ..ml.kernels import canonical_name
from ..ml.metrics import regression_metrics
from ..ml.prepare import make_pipeline
from ..ml.search import import_search_csv
from ..models import ModelRun, Preparation
from . import advance_phase, json_dumps, log_action
from .prep_service import load_prep_arrays


def fit_and_store(storage, run: ModelRun, arrays: dict, scaler: str, kernel: str, params: dict) -> ModelRun:
    """Ajusta el pipeline, guarda joblib y predicciones y completa las métricas del ModelRun (ya con id)."""
    Xtr, Xte = arrays["X_train"], arrays["X_test"]
    ytr, yte = arrays["y_train"], arrays["y_test"]
    pipe = make_pipeline(scaler, kernel, **params)
    t0 = time.perf_counter()
    pipe.fit(Xtr, ytr)
    fit_seconds = time.perf_counter() - t0
    p_tr = pipe.predict(Xtr)
    p_te = pipe.predict(Xte)
    m = regression_metrics(yte, p_te)

    mdir = storage.path("models")
    mdir.mkdir(parents=True, exist_ok=True)
    model_path = mdir / f"{run.id}.joblib"
    preds_path = mdir / f"{run.id}_preds.npz"
    joblib.dump(pipe, model_path)
    np.savez(
        preds_path,
        y_true=np.concatenate([ytr, yte]),
        y_pred=np.concatenate([p_tr, p_te]),
        idx=np.concatenate([arrays["idx_train"], arrays["idx_test"]]),
        is_test=np.concatenate([np.zeros(len(ytr), dtype=bool), np.ones(len(yte), dtype=bool)]),
    )
    run.kernel = canonical_name(kernel)
    run.scaler_name = scaler
    run.params_json = json_dumps(params)
    run.r2 = m["r2"]
    run.mae = m["mae"]
    run.rmse = m["rmse"]
    run.medae = m["medae"]
    run.r2_train = float(r2_score(ytr, p_tr))
    run.fit_seconds = float(fit_seconds)
    run.model_path = storage.rel(model_path)
    run.preds_path = storage.rel(preds_path)
    run.sklearn_version = sklearn.__version__
    run.status = "ok"
    run.error_msg = None
    return run


def train_manual(session, storage, project, prep: Preparation, scaler: str, kernel: str, params: dict,
                 origin: str = "manual", job_id: int | None = None, user_email: str | None = None) -> ModelRun:
    run = ModelRun(project_id=project.id, preparation_id=prep.id, job_id=job_id, origin=origin,
                   scaler_name=scaler, kernel=canonical_name(kernel), params_json=json_dumps(params),
                   status="ok")
    session.add(run)
    session.flush()
    try:
        fit_and_store(storage, run, load_prep_arrays(storage, prep), scaler, kernel, params)
    except Exception as exc:  # el error queda registrado en la tabla de modelos
        run.status = "error"
        run.error_msg = str(exc)
        raise
    finally:
        log_action(session, project, user_email, "entrenar_modelo", f"{origin} {kernel} {scaler}")
    return run


def import_search_results(session, storage, project, prep: Preparation | None, csv_path,
                          user_email: str | None = None) -> list[ModelRun]:
    rows = import_search_csv(csv_path)
    created = []
    for row in rows:
        run = ModelRun(project_id=project.id, preparation_id=prep.id if prep else None, origin="imported",
                       scaler_name=row["scaler_name"], kernel=row["kernel"],
                       params_json=json_dumps(row["params"]), cv_mean=row["cv_mean"], cv_std=row["cv_std"],
                       r2=row["r2"], status="ok")
        session.add(run)
        created.append(run)
    session.flush()
    log_action(session, project, user_email, "importar_busqueda", f"{len(created)} filas")
    return created


def retrain(session, storage, project, run: ModelRun, prep: Preparation) -> ModelRun:
    params = json.loads(run.params_json or "{}")
    run.preparation_id = prep.id
    session.flush()
    try:
        fit_and_store(storage, run, load_prep_arrays(storage, prep), run.scaler_name, run.kernel, params)
    except Exception as exc:
        run.status = "error"
        run.error_msg = str(exc)
        raise
    return run


def delete_model(session, storage, project, run: ModelRun) -> None:
    for rel in (run.model_path, run.preds_path):
        if rel:
            p = storage.abs(rel)
            if p.exists():
                p.unlink()
    if project.selected_model_id == run.id:
        project.selected_model_id = None
    session.delete(run)


def select_model(session, project, run: ModelRun, user_email: str | None = None) -> None:
    if run.status != "ok" or not run.model_path:
        raise ValueError("Solo puede seleccionar un modelo entrenado con archivo joblib")
    for other in project.model_runs.all():
        other.is_selected = False
    run.is_selected = True
    project.selected_model_id = run.id
    advance_phase(project, "evaluacion")
    log_action(session, project, user_email, "seleccionar_modelo", f"modelo {run.id}")


def run_search_job(session, storage, job_id: int, project, prep_id: int, scalers: list[str],
                   kernels: list[str], n_iter: int, cv: int, progress_cb, should_cancel) -> dict:
    """Búsqueda aleatoria (trabajo en segundo plano): crea un ModelRun por par con joblib."""
    from ..ml.search import run_random_search
    from ..models import Preparation as _Prep

    prep = session.get(_Prep, prep_id)
    arrays = load_prep_arrays(storage, prep)
    results = run_random_search(arrays["X_train"], arrays["y_train"], arrays["X_test"], arrays["y_test"],
                                scalers=scalers, kernels=kernels, n_iter=n_iter, cv=cv,
                                random_state=2025, progress_cb=progress_cb, should_cancel=should_cancel)
    cv_dump, run_ids = [], []
    for r in results:
        run = train_manual(session, storage, project, prep, r["scaler_name"], r["kernel"], r["params"],
                           origin="search", job_id=job_id)
        run.cv_mean = r["cv_mean"]
        run.cv_std = r["cv_std"]
        run_ids.append(run.id)
        cv_dump.append({"scaler": r["scaler_name"], "kernel": r["kernel"], "cv_results": r["cv_results"]})
    session.flush()
    out = storage.path("models", f"search_{job_id}_cv.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(cv_dump, ensure_ascii=False, default=str), encoding="utf-8")
    advance_phase(project, "modelado")
    return {"model_ids": run_ids, "pairs": len(results), "cv_file": storage.rel(out)}
