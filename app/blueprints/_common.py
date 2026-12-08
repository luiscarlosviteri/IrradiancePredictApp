"""Helpers compartidos por los blueprints: respuestas JSON, serialización, lanzamiento de jobs."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from flask import current_app, jsonify, request

from ..extensions import db
from ..jobs.runner import job_runner
from ..models import Job, Project
from ..storage import ProjectStorage


def get_project(pid: int) -> Project:
    return db.get_or_404(Project, pid)


def storage_for(project: Project) -> ProjectStorage:
    return ProjectStorage.for_project(current_app.config["PROJECTS_DIR"], project.id)


def ok(**data):
    return jsonify(ok=True, **data)


def fail(message: str, code: int = 400):
    return jsonify(ok=False, error=message), code


def json_body() -> dict:
    return request.get_json(silent=True) or {}


def save_upload_tmp(file_storage, suffix: str) -> Path:
    fd, name = tempfile.mkstemp(suffix=suffix)
    import os

    os.close(fd)
    file_storage.save(name)
    return Path(name)


def model_dict(m) -> dict:
    return {
        "id": m.id,
        "origin": m.origin,
        "scaler": m.scaler_name,
        "kernel": m.kernel,
        "params": m.params,
        "cv_mean": m.cv_mean,
        "cv_std": m.cv_std,
        "r2": m.r2,
        "mae": m.mae,
        "rmse": m.rmse,
        "medae": m.medae,
        "r2_train": m.r2_train,
        "fit_seconds": m.fit_seconds,
        "is_selected": bool(m.is_selected),
        "has_model": bool(m.model_path),
        "status": m.status,
        "error_msg": m.error_msg,
        "preparation_id": m.preparation_id,
    }


def job_dict(j: Job) -> dict:
    log_lines = (j.log or "").splitlines()
    seconds = None
    if j.started_at and j.finished_at:
        seconds = (j.finished_at - j.started_at).total_seconds()
    return {
        "id": j.id,
        "kind": j.kind,
        "status": j.status,
        "progress": j.progress,
        "done_units": j.done_units,
        "total_units": j.total_units,
        "message": j.message,
        "log_tail": log_lines[-30:],
        "result": json.loads(j.result_json or "{}"),
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "finished_at": j.finished_at.isoformat() if j.finished_at else None,
        "seconds": seconds,
        "cancel_requested": bool(j.cancel_requested),
    }


def submit_job(project: Project, kind: str, params: dict, fn, extra: dict) -> Job:
    """Crea la fila Job, confirma y la envía al ejecutor en segundo plano."""
    job = Job(project_id=project.id, kind=kind, status="pending", params_json=json.dumps(params),
              message="En cola")
    db.session.add(job)
    db.session.commit()
    ctx = {"db_url": job_runner.db_url, "projects_dir": job_runner.projects_dir,
           "project_id": project.id, **extra}
    job_runner.submit(fn, job.id, ctx)
    return job
