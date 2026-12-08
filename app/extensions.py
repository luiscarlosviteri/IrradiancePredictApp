"""SQLAlchemy y ejecutor de trabajos."""
from __future__ import annotations

from flask_sqlalchemy import SQLAlchemy

from .jobs.runner import job_runner

db = SQLAlchemy()


def init_extensions(app) -> None:
    db.init_app(app)
    job_runner.configure(
        executor=app.config["JOB_EXECUTOR"],
        workers=app.config["JOB_WORKERS"],
        db_url=app.config["SQLALCHEMY_DATABASE_URI"],
        projects_dir=str(app.config["PROJECTS_DIR"]),
    )
