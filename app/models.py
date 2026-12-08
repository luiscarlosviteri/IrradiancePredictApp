"""Tablas SQLAlchemy (§2 de la arquitectura). Fechas en UTC naive."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .extensions import db


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(255))
    picture = db.Column(db.String(500))
    last_login = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(20), default="admin", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    token_version = db.Column(db.Integer, default=0, nullable=False)


class RevokedToken(db.Model):
    __tablename__ = "revoked_token"
    jti = db.Column(db.String(64), primary_key=True)
    expires_at = db.Column(db.DateTime, nullable=False, index=True)


class LoginAttempt(db.Model):
    __tablename__ = "login_attempt"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    ip = db.Column(db.String(64), nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False, index=True)


class Project(db.Model):
    __tablename__ = "project"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), unique=True, nullable=False)
    description = db.Column(db.Text, default="")
    target_name = db.Column(db.String(80), default="")
    units = db.Column(db.String(40), default="")
    territory = db.Column(db.String(150), default="")
    phase = db.Column(db.String(20), default="negocio", nullable=False)
    archived = db.Column(db.Boolean, default=False, nullable=False)
    selected_model_id = db.Column(
        db.Integer, db.ForeignKey("model_run.id", use_alter=True, name="fk_project_selected_model"),
        nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    datasets = db.relationship("Dataset", back_populates="project", lazy="dynamic",
                               cascade="all, delete-orphan")
    shapes = db.relationship("Shape", back_populates="project", lazy="dynamic",
                             cascade="all, delete-orphan")
    grids = db.relationship("Grid", back_populates="project", lazy="dynamic",
                            cascade="all, delete-orphan")
    preparations = db.relationship("Preparation", back_populates="project", lazy="dynamic",
                                   cascade="all, delete-orphan")
    model_runs = db.relationship("ModelRun", back_populates="project", lazy="dynamic",
                                 cascade="all, delete-orphan",
                                 foreign_keys="ModelRun.project_id")
    jobs = db.relationship("Job", back_populates="project", lazy="dynamic",
                           cascade="all, delete-orphan")
    deployments = db.relationship("Deployment", back_populates="project", lazy="dynamic",
                                  cascade="all, delete-orphan")


class Dataset(db.Model):
    __tablename__ = "dataset"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    stored_path = db.Column(db.String(500), nullable=False)
    n_rows = db.Column(db.Integer, default=0)
    n_cols = db.Column(db.Integer, default=0)
    columns_json = db.Column(db.Text, default="[]")
    sep = db.Column(db.String(2), default=",")
    preview_json = db.Column(db.Text, default="[]")
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="datasets")
    mapping = db.relationship("ColumnMapping", back_populates="dataset", uselist=False,
                              cascade="all, delete-orphan", foreign_keys="ColumnMapping.dataset_id")

    @property
    def columns(self) -> list[str]:
        return json.loads(self.columns_json or "[]")

    @property
    def preview(self) -> list[dict]:
        return json.loads(self.preview_json or "[]")


class ColumnMapping(db.Model):
    __tablename__ = "column_mapping"
    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey("dataset.id"), nullable=True, index=True)
    grid_id = db.Column(db.Integer, db.ForeignKey("grid.id"), nullable=True, index=True)
    x_col = db.Column(db.String(80), nullable=False)
    y_col = db.Column(db.String(80), nullable=False)
    target_col = db.Column(db.String(80), nullable=True)
    feature_cols_json = db.Column(db.Text, default="[]")
    epsg = db.Column(db.Integer, default=3857)
    names_inverted = db.Column(db.Boolean, default=False)
    pct_inside = db.Column(db.Float, nullable=True)
    confirmed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    dataset = db.relationship("Dataset", back_populates="mapping", foreign_keys=[dataset_id])
    grid = db.relationship("Grid", back_populates="mapping", foreign_keys=[grid_id])

    @property
    def feature_cols(self) -> list[str]:
        return json.loads(self.feature_cols_json or "[]")


class Shape(db.Model):
    __tablename__ = "shape"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    original_name = db.Column(db.String(255))
    source_epsg = db.Column(db.Integer)
    area_km2 = db.Column(db.Float)
    bbox_4326_json = db.Column(db.Text)
    bbox_3857_json = db.Column(db.Text)
    polygon_path = db.Column(db.String(500))
    geojson_path = db.Column(db.String(500))
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="shapes")

    @property
    def bbox_3857(self) -> tuple:
        return tuple(json.loads(self.bbox_3857_json))

    @property
    def bbox_4326(self) -> list:
        return json.loads(self.bbox_4326_json)


class Grid(db.Model):
    __tablename__ = "grid"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    origin = db.Column(db.String(12), nullable=False)
    filename = db.Column(db.String(255))
    stored_path = db.Column(db.String(500), nullable=False)
    n_points = db.Column(db.Integer, default=0)
    dx = db.Column(db.Float)
    dy = db.Column(db.Float)
    nx = db.Column(db.Integer)
    ny = db.Column(db.Integer)
    bbox_3857_json = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="grids")
    mapping = db.relationship("ColumnMapping", back_populates="grid", uselist=False,
                              cascade="all, delete-orphan", foreign_keys="ColumnMapping.grid_id")


class Preparation(db.Model):
    __tablename__ = "preparation"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    version = db.Column(db.Integer, nullable=False)
    target_col = db.Column(db.String(80), nullable=False)
    feature_cols_json = db.Column(db.Text, default="[]")
    null_strategy = db.Column(db.String(12), default="drop")
    outlier_strategy = db.Column(db.String(12), default="none")
    scaler_name = db.Column(db.String(20), default="none")
    test_size = db.Column(db.Float, default=0.2)
    random_state = db.Column(db.Integer, default=2025)
    n_rows_before = db.Column(db.Integer, default=0)
    n_rows_after = db.Column(db.Integer, default=0)
    n_train = db.Column(db.Integer, default=0)
    n_test = db.Column(db.Integer, default=0)
    n_null_removed = db.Column(db.Integer, default=0)
    n_outliers_removed = db.Column(db.Integer, default=0)
    data_path = db.Column(db.String(500), nullable=False)
    is_active = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="preparations")

    @property
    def feature_cols(self) -> list[str]:
        return json.loads(self.feature_cols_json or "[]")


class ModelRun(db.Model):
    __tablename__ = "model_run"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    preparation_id = db.Column(db.Integer, db.ForeignKey("preparation.id"), nullable=True)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id"), nullable=True)
    origin = db.Column(db.String(20), nullable=False)
    scaler_name = db.Column(db.String(20), default="none")
    kernel = db.Column(db.String(30), nullable=False)
    params_json = db.Column(db.Text, default="{}")
    cv_mean = db.Column(db.Float)
    cv_std = db.Column(db.Float)
    r2 = db.Column(db.Float)
    mae = db.Column(db.Float)
    rmse = db.Column(db.Float)
    medae = db.Column(db.Float)
    r2_train = db.Column(db.Float)
    fit_seconds = db.Column(db.Float)
    model_path = db.Column(db.String(500))
    preds_path = db.Column(db.String(500))
    sklearn_version = db.Column(db.String(20))
    status = db.Column(db.String(10), default="ok", nullable=False)
    error_msg = db.Column(db.Text)
    is_selected = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="model_runs", foreign_keys=[project_id])

    @property
    def params(self) -> dict:
        return json.loads(self.params_json or "{}")


class Job(db.Model):
    __tablename__ = "job"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    kind = db.Column(db.String(20), nullable=False)
    status = db.Column(db.String(12), default="pending", nullable=False)
    progress = db.Column(db.Float, default=0.0)
    done_units = db.Column(db.Integer, default=0)
    total_units = db.Column(db.Integer, default=0)
    message = db.Column(db.String(255), default="")
    log = db.Column(db.Text, default="")
    params_json = db.Column(db.Text, default="{}")
    result_json = db.Column(db.Text, default="{}")
    cancel_requested = db.Column(db.Boolean, default=False, nullable=False)
    started_at = db.Column(db.DateTime)
    finished_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="jobs")


class Deployment(db.Model):
    __tablename__ = "deployment"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=False, index=True)
    model_run_id = db.Column(db.Integer, db.ForeignKey("model_run.id"), nullable=False)
    job_id = db.Column(db.Integer, db.ForeignKey("job.id"), nullable=True)
    source = db.Column(db.String(12), nullable=False)
    variogram_model = db.Column(db.String(20), default="spherical")
    nlags = db.Column(db.Integer, default=450)
    block_size = db.Column(db.Integer, default=5000)
    status = db.Column(db.String(12), default="pending", nullable=False)
    vmin = db.Column(db.Float)
    vmax = db.Column(db.Float)
    units = db.Column(db.String(40), default="")
    z_path = db.Column(db.String(500))
    ss_path = db.Column(db.String(500))
    variogram_json = db.Column(db.Text)
    png_path = db.Column(db.String(500))
    tif3857_path = db.Column(db.String(500))
    tif4326_path = db.Column(db.String(500))
    kmz_path = db.Column(db.String(500))
    bounds_4326_json = db.Column(db.Text)
    bounds_3857_json = db.Column(db.Text)
    width = db.Column(db.Integer)
    height = db.Column(db.Integer)
    title = db.Column(db.String(150), default="")
    description = db.Column(db.Text, default="")
    error_msg = db.Column(db.Text)
    slug = db.Column(db.String(40), unique=True, nullable=True)
    published = db.Column(db.Boolean, default=False, nullable=False)
    published_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    project = db.relationship("Project", back_populates="deployments")
    model_run = db.relationship("ModelRun", foreign_keys=[model_run_id])

    @property
    def bounds_4326(self):
        return json.loads(self.bounds_4326_json) if self.bounds_4326_json else None


class AuditLog(db.Model):
    __tablename__ = "audit_log"
    id = db.Column(db.Integer, primary_key=True)
    project_id = db.Column(db.Integer, db.ForeignKey("project.id"), nullable=True, index=True)
    user_email = db.Column(db.String(255))
    action = db.Column(db.String(80), nullable=False)
    detail = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
