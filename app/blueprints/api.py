"""API JSON para Highcharts, Google Maps y polling de jobs (todas exigen administrador)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
from flask import Blueprint, abort, current_app, jsonify, request, send_file
from sqlalchemy import select

from ..auth_jwt import authenticate, expires_seconds, issue_token
from ..extensions import db
from ..geo.colors import legend_stops
from ..geo.crs import bounds_to_4326, to_3857, transformer
from ..models import Dataset, Deployment, Grid, Job, ModelRun, Shape
from ..security import admin_required
from ..services import eda
from ..services.grids import load_grid_xy
from ..services.prep_service import active_dataset, active_preparation
from ._common import fail, get_project, job_dict, json_body, storage_for

bp = Blueprint("api", __name__, url_prefix="/api")
SEED = 2025


# ---------------------------------------------------------------- token para clientes (Bearer)
@bp.post("/auth/token")
def auth_token():  # endpoint "api.auth_token" (exento de CSRF)
    if not request.is_json:
        return fail("Se requiere Content-Type: application/json", 415)
    body = json_body()
    user, status, msg = authenticate(str(body.get("email") or ""), str(body.get("password") or ""))
    if user is None:
        return fail(msg, status)
    token, _claims = issue_token(user)
    return jsonify(ok=True, access_token=token, token_type="Bearer", expires_in=expires_seconds())


def _sample_frame(pid: int) -> pd.DataFrame:
    ds = active_dataset(db.session, pid)
    if ds is None or ds.mapping is None or not ds.mapping.confirmed:
        abort(400, description="Confirme el mapeo del dataset activo")
    return pd.read_csv(storage_for(get_project(pid)).path("data", "dataset_3857.csv"))


def _target(pid: int) -> str:
    ds = active_dataset(db.session, pid)
    return ds.mapping.target_col if ds and ds.mapping else ""


# ---------------------------------------------------------------- jobs
@bp.get("/jobs/<int:jid>")
@admin_required
def job_status(jid: int):
    job = db.session.get(Job, jid)
    if job is None:
        return fail("Trabajo no encontrado", 404)
    return jsonify_ok(job_dict(job))


@bp.post("/jobs/<int:jid>/cancel")
@admin_required
def job_cancel(jid: int):
    job = db.session.get(Job, jid)
    if job is None:
        return fail("Trabajo no encontrado", 404)
    job.cancel_requested = True
    db.session.commit()
    return jsonify_ok({"ok": True})


def jsonify_ok(payload: dict):
    from flask import jsonify

    if "ok" not in payload:
        payload = {"ok": True, **payload}
    return jsonify(payload)


# ---------------------------------------------------------------- EDA (Highcharts)
@bp.get("/projects/<int:pid>/eda/stats")
@admin_required
def eda_stats(pid: int):
    df = _sample_frame(pid)
    return jsonify_ok(eda.stats(df, list(df.columns)))


@bp.get("/projects/<int:pid>/eda/hist")
@admin_required
def eda_hist(pid: int):
    df = _sample_frame(pid)
    col = request.args.get("col", "")
    if col not in df.columns or not eda.numeric_cols(df, [col]):
        return fail("Variable no numérica o inexistente")
    return jsonify_ok(eda.histogram(df, col, int(request.args.get("bins", 20))))


@bp.get("/projects/<int:pid>/eda/box")
@admin_required
def eda_box(pid: int):
    df = _sample_frame(pid)
    return jsonify_ok(eda.boxplot(df, [c for c in _numeric_list(df, pid) if c not in ("x", "y")]))


@bp.get("/projects/<int:pid>/eda/corr")
@admin_required
def eda_corr(pid: int):
    df = _sample_frame(pid)
    return jsonify_ok(eda.corr(df, _numeric_list(df, pid)))


@bp.get("/projects/<int:pid>/eda/scatter")
@admin_required
def eda_scatter(pid: int):
    df = _sample_frame(pid)
    col, target = request.args.get("col", ""), _target(pid)
    if col not in df.columns or target not in df.columns:
        return fail("Variable inexistente")
    return jsonify_ok(eda.scatter(df, col, target))


def _numeric_list(df: pd.DataFrame, pid: int) -> list[str]:
    cols = list(df.columns)
    return eda.numeric_cols(df, cols)


# ---------------------------------------------------------------- geo
@bp.get("/projects/<int:pid>/geo/shape.geojson")
@admin_required
def geo_shape(pid: int):
    shape = db.session.execute(select(Shape).where(Shape.project_id == pid,
                                                   Shape.is_active.is_(True))).scalars().first()
    if shape is None:
        return fail("No hay shape activo", 404)
    return send_file(storage_for(shape.project).abs(shape.geojson_path), mimetype="application/json")


def _bounds_from_xy(x: np.ndarray, y: np.ndarray) -> dict:
    return bounds_to_4326(float(x.min()), float(y.min()), float(x.max()), float(y.max()), 3857)


@bp.get("/projects/<int:pid>/geo/bounds")
@admin_required
def geo_bounds(pid: int):
    shape = db.session.execute(select(Shape).where(Shape.project_id == pid,
                                                   Shape.is_active.is_(True))).scalars().first()
    shape_b = None
    if shape:
        w, s, e, n = shape.bbox_4326
        shape_b = {"west": w, "south": s, "east": e, "north": n}
    ds = active_dataset(db.session, pid)
    ds_b = None
    if ds is not None and ds.mapping is not None and ds.mapping.confirmed:
        df = pd.read_csv(storage_for(get_project(pid)).path("data", "dataset_3857.csv"), usecols=["x", "y"])
        ds_b = _bounds_from_xy(df["x"].to_numpy(float), df["y"].to_numpy(float))
    grid = db.session.execute(select(Grid).where(Grid.project_id == pid,
                                                 Grid.is_active.is_(True))).scalars().first()
    grid_b = None
    if grid is not None:
        gx, gy = load_grid_xy(storage_for(get_project(pid)), grid)
        grid_b = _bounds_from_xy(gx, gy)
    return jsonify_ok({"shape": shape_b, "dataset": ds_b, "grid": grid_b})


@bp.get("/projects/<int:pid>/geo/points")
@admin_required
def geo_points(pid: int):
    project = get_project(pid)
    storage = storage_for(project)
    source = request.args.get("source", "dataset")
    max_n = max(1, min(int(request.args.get("max", 5000)), 5000))
    t = transformer(3857, 4326)

    def to_web(x, y):
        lng, lat = t.transform(np.asarray(x, float), np.asarray(y, float))
        return np.asarray(lat), np.asarray(lng)

    if source == "grid":
        grid = db.session.execute(select(Grid).where(Grid.project_id == pid,
                                                     Grid.is_active.is_(True))).scalars().first()
        if grid is None:
            return fail("No hay malla activa", 404)
        gx, gy = load_grid_xy(storage, grid)
        rng = np.random.default_rng(SEED)
        pick = rng.choice(len(gx), size=min(max_n, len(gx)), replace=False)
        lat, lng = to_web(gx[pick], gy[pick])
        pts = [{"lat": float(a), "lng": float(b), "v": None} for a, b in zip(lat, lng)]
        return jsonify_ok({"source": "grid", "n_total": int(len(gx)), "n_shown": len(pts),
                           "vmin": None, "vmax": None, "units": project.units, "points": pts, "legend": []})

    df = _sample_frame(pid)
    target = _target(pid)
    if source == "pred":
        model_id = request.args.get("model_id")
        run = db.session.get(ModelRun, int(model_id)) if model_id else None
        if run is None or run.project_id != pid or not run.preds_path:
            return fail("Modelo sin predicciones")
        with np.load(storage.abs(run.preds_path), allow_pickle=False) as npz:
            idx = npz["idx"].astype(int)
            yt, yp = npz["y_true"], npz["y_pred"]
        x, y = df["x"].to_numpy(float)[idx], df["y"].to_numpy(float)[idx]
        lat, lng = to_web(x, y)
        sel = _subsample(len(idx), max_n)
        vals = np.concatenate([yt, yp])
        vmin, vmax = float(np.nanmin(vals)), float(np.nanmax(vals))
        pts = [{"lat": float(lat[i]), "lng": float(lng[i]), "v": float(yp[i]),
                "real": float(yt[i]), "pred": float(yp[i]), "res": float(yt[i] - yp[i])} for i in sel]
        return jsonify_ok({"source": "pred", "n_total": int(len(idx)), "n_shown": len(pts), "vmin": vmin,
                           "vmax": vmax, "units": project.units, "points": pts,
                           "legend": legend_stops(vmin, vmax)})

    sel = _subsample(len(df), max_n)
    x, y = df["x"].to_numpy(float), df["y"].to_numpy(float)
    v = df[target].to_numpy(float) if target in df.columns else np.full(len(df), np.nan)
    lat, lng = to_web(x[sel], y[sel])
    vmin, vmax = float(np.nanmin(v)), float(np.nanmax(v))
    pts = [{"lat": float(a), "lng": float(b), "v": float(c)} for a, b, c in zip(lat, lng, v[sel])]
    return jsonify_ok({"source": "dataset", "n_total": int(len(df)), "n_shown": len(pts), "vmin": vmin,
                       "vmax": vmax, "units": project.units, "points": pts, "legend": legend_stops(vmin, vmax)})


def _subsample(n: int, max_n: int) -> np.ndarray:
    if n <= max_n:
        return np.arange(n)
    return np.sort(np.random.default_rng(SEED).choice(n, size=max_n, replace=False))


# ---------------------------------------------------------------- modelos (Evaluación)
@bp.get("/projects/<int:pid>/models/compare")
@admin_required
def models_compare(pid: int):
    get_project(pid)
    runs = db.session.execute(select(ModelRun).where(ModelRun.project_id == pid, ModelRun.status == "ok")
                              .order_by(ModelRun.id)).scalars().all()
    from ._common import model_dict

    rows = [{**model_dict(r), "id": r.id} for r in runs]
    labels = [f"#{r.id} {r.kernel}/{r.scaler_name}" for r in runs]
    chart = {"categories": labels, "r2": [r.r2 for r in runs], "mae": [r.mae for r in runs],
             "rmse": [r.rmse for r in runs]}
    return jsonify_ok({"rows": rows, "chart": chart})


@bp.get("/models/<int:mid>/real-vs-pred")
@admin_required
def model_real_vs_pred(mid: int):
    run = _run_or_404(mid)
    arr = _preds(run)
    tr = np.column_stack([arr["y_true"][arr["is_test"] == 0], arr["y_pred"][arr["is_test"] == 0]])
    te = np.column_stack([arr["y_true"][arr["is_test"] == 1], arr["y_pred"][arr["is_test"] == 1]])
    lo = float(min(arr["y_true"].min(), arr["y_pred"].min()))
    hi = float(max(arr["y_true"].max(), arr["y_pred"].max()))
    return jsonify_ok({"train": tr.tolist(), "test": te.tolist(), "line": [[lo, lo], [hi, hi]], "r2": run.r2})


@bp.get("/models/<int:mid>/residuals")
@admin_required
def model_residuals(mid: int):
    run = _run_or_404(mid)
    arr = _preds(run)
    res = arr["y_true"] - arr["y_pred"]
    counts, edges = np.histogram(res, bins=20)
    cats = [f"{edges[i]:.3g}–{edges[i + 1]:.3g}" for i in range(len(counts))]
    return jsonify_ok({"scatter": np.column_stack([arr["y_pred"], res]).tolist(),
                       "hist": {"categories": cats, "counts": counts.astype(int).tolist()},
                       "mean": float(res.mean()), "std": float(res.std())})


def _run_or_404(mid: int) -> ModelRun:
    run = db.session.get(ModelRun, mid)
    if run is None or not run.preds_path:
        abort(404)
    return run


def _preds(run: ModelRun) -> dict:
    with np.load(storage_for(run.project).abs(run.preds_path), allow_pickle=False) as npz:
        return {k: npz[k] for k in npz.files}


# ---------------------------------------------------------------- despliegue
def _meta(dep: Deployment) -> dict:
    from flask import url_for

    return {
        "id": dep.id, "source": dep.source, "status": dep.status, "title": dep.title,
        "description": dep.description, "vmin": dep.vmin, "vmax": dep.vmax, "units": dep.units,
        "bounds_4326": dep.bounds_4326, "width": dep.width, "height": dep.height,
        "overlay_url": url_for("api.deployment_overlay", did=dep.id),
        "legend": legend_stops(dep.vmin, dep.vmax) if dep.vmin is not None else [],
        "published": bool(dep.published), "slug": dep.slug,
        "public_url": f"/p/{dep.slug}" if dep.slug and dep.published else None,
        "downloads": {k: bool(getattr(dep, v)) for k, v in
                      {"png": "png_path", "tif3857": "tif3857_path", "tif4326": "tif4326_path",
                       "kmz": "kmz_path"}.items()},
        "error_msg": dep.error_msg,
    }


@bp.get("/deployments/<int:did>/meta")
@admin_required
def deployment_meta(did: int):
    dep = _dep_or_404(did)
    return jsonify_ok(_meta(dep))


@bp.get("/deployments/<int:did>/overlay.png")
@admin_required
def deployment_overlay(did: int):
    dep = _dep_or_404(did)
    if not dep.png_path:
        abort(404)
    resp = send_file(storage_for(dep.project).abs(dep.png_path), mimetype="image/png")
    resp.headers["Cache-Control"] = "private"
    return resp


@bp.get("/deployments/<int:did>/variogram")
@admin_required
def deployment_variogram(did: int):
    dep = _dep_or_404(did)
    return jsonify_ok(json.loads(dep.variogram_json or "{}"))


@bp.get("/projects/<int:pid>/deployments/compare")
@admin_required
def deployments_compare(pid: int):
    get_project(pid)
    pred = db.session.execute(select(Deployment).where(Deployment.project_id == pid,
                                                       Deployment.source == "predicted",
                                                       Deployment.status == "done")
                              .order_by(Deployment.id.desc())).scalars().first()
    orig = db.session.execute(select(Deployment).where(Deployment.project_id == pid,
                                                       Deployment.source == "original",
                                                       Deployment.status == "done")
                              .order_by(Deployment.id.desc())).scalars().first()
    if pred is None or orig is None:
        return fail("Se necesitan los mapas predicho y original terminados", 404)
    storage = storage_for(pred.project)
    zp = np.load(storage.abs(pred.z_path))
    zo = np.load(storage.abs(orig.z_path))
    both = np.isfinite(zp) & np.isfinite(zo)
    mad = float(np.mean(np.abs(zp[both] - zo[both]))) if both.any() else None
    vmin = float(min(pred.vmin, orig.vmin))
    vmax = float(max(pred.vmax, orig.vmax))
    return jsonify_ok({"predicted": _meta(pred), "original": _meta(orig), "mean_abs_diff": mad,
                       "vmin": vmin, "vmax": vmax})


def _dep_or_404(did: int) -> Deployment:
    dep = db.session.get(Deployment, did)
    if dep is None:
        abort(404)
    return dep
