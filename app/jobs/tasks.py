"""Tareas ejecutadas en el worker (nivel módulo, picklables). Reciben solo tipos simples."""
from __future__ import annotations

import traceback
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.orm import sessionmaker

from ..geo.kriging import JobCancelled
from ..ml.search import SearchCancelled
from ..storage import ProjectStorage
from .store import JobStore, make_engine, _now


def _open(db_url: str):
    engine = make_engine(db_url)
    return engine, sessionmaker(bind=engine, future=True)()


def task_search(job_id: int, ctx: dict) -> None:
    from ..models import Job, Project
    from ..services.training import run_search_job

    store = JobStore.for_url(ctx["db_url"])
    store.update(job_id, status="running", started_at=_now())
    engine, session = _open(ctx["db_url"])
    try:
        project = session.get(Project, ctx["project_id"])
        storage = ProjectStorage.for_project(ctx["projects_dir"], project.id)

        def progress(done, total, msg):
            store.progress(job_id, done, total, msg)
            store.append_log(job_id, msg)

        result = run_search_job(session, storage, job_id, project, ctx["prep_id"], ctx["scalers"],
                                ctx["kernels"], int(ctx["n_iter"]), int(ctx["cv"]),
                                progress, lambda: store.is_cancel_requested(job_id))
        session.commit()
        store.finish(job_id, "done", result)
    except SearchCancelled:
        session.rollback()
        store.finish(job_id, "cancelled", message="Cancelado por el usuario")
    except Exception as exc:  # el error queda en la tabla job
        session.rollback()
        store.append_log(job_id, traceback.format_exc())
        store.finish(job_id, "error", {"error": str(exc)}, message=str(exc))
    finally:
        session.close()
        engine.dispose()


def task_kriging(job_id: int, ctx: dict) -> None:
    from ..models import Deployment
    from ..services.deployment import run_kriging_job

    store = JobStore.for_url(ctx["db_url"])
    store.update(job_id, status="running", started_at=_now())
    engine, session = _open(ctx["db_url"])
    ids = [int(i) for i in ctx["deployment_ids"]]
    try:
        storage = ProjectStorage(Path(ctx["projects_dir"]) / str(ctx["project_id"]))

        def progress(done, total):
            store.progress(job_id, done, total, f"Kriging: {done} de {total} puntos")

        def cancel():
            return store.is_cancel_requested(job_id)

        result = run_kriging_job(session, storage, ids, progress, cancel)
        session.commit()
        store.finish(job_id, "done", result)
    except JobCancelled:
        session.rollback()
        session.execute(update(Deployment).where(Deployment.id.in_(ids)).values(status="error",
                                                                              error_msg="Cancelado"))
        session.commit()
        store.finish(job_id, "cancelled", message="Cancelado por el usuario")
    except Exception as exc:
        session.rollback()
        session.execute(update(Deployment).where(Deployment.id.in_(ids))
                        .values(status="error", error_msg=str(exc)[:500]))
        session.commit()
        store.append_log(job_id, traceback.format_exc())
        store.finish(job_id, "error", {"error": str(exc)}, message=str(exc))
    finally:
        session.close()
        engine.dispose()
