"""Fase 6: kriging ordinario de predichos/originales sobre la malla y exportación de capas."""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
import shapely
from sqlalchemy import select

from ..geo.export import export_all
from ..geo.kriging import krige_blocks
from ..geo.raster import grid_spec_from_points, matrix_to_rgba, points_to_matrix
from ..geo.shapes import load_polygon
from ..models import Deployment, Grid, Preparation, Shape
from . import advance_phase, json_dumps, log_action
from .grids import load_grid_xy
from .prep_service import load_prep_arrays

SOURCES = ("predicted", "original")


def create_deployments(session, project, model_run, sources: list[str], variogram_model: str,
                       nlags: int, block_size: int, user_email: str | None = None) -> list[Deployment]:
    deps = []
    for src in sources:
        if src not in SOURCES:
            raise ValueError("Fuente no válida; use 'predicted' u 'original'")
        label = "predicho" if src == "predicted" else "original"
        dep = Deployment(project_id=project.id, model_run_id=model_run.id, source=src,
                         variogram_model=variogram_model, nlags=nlags, block_size=block_size,
                         status="pending", units=project.units or "", title=f"{project.name} · {label}",
                         description=project.description or "")
        session.add(dep)
        deps.append(dep)
    session.flush()
    log_action(session, project, user_email, "kriging_solicitado", ",".join(sources))
    return deps


def run_kriging_job(session, storage, deployment_ids: list[int], progress_cb, should_cancel) -> dict:
    deps = session.execute(select(Deployment).where(Deployment.id.in_(deployment_ids))
                           .order_by(Deployment.id)).scalars().all()
    if not deps:
        raise ValueError("No hay despliegues para procesar")
    project = deps[0].project
    model = deps[0].model_run
    prep = session.get(Preparation, model.preparation_id)
    arrays = load_prep_arrays(storage, prep)
    pipe = joblib.load(storage.abs(model.model_path))

    sample = pd.read_csv(storage.path("data", "dataset_3857.csv"))
    X_all = np.concatenate([arrays["X_train"], arrays["X_test"]])
    y_all = np.concatenate([arrays["y_train"], arrays["y_test"]])
    idx_all = np.concatenate([arrays["idx_train"], arrays["idx_test"]]).astype(int)
    xs = sample["x"].to_numpy(float)[idx_all]
    ys = sample["y"].to_numpy(float)[idx_all]
    yp_all = pipe.predict(X_all)

    grid = session.execute(select(Grid).where(Grid.project_id == project.id,
                                              Grid.is_active.is_(True))).scalars().first()
    shape = session.execute(select(Shape).where(Shape.project_id == project.id,
                                                Shape.is_active.is_(True))).scalars().first()
    if grid is None or shape is None:
        raise ValueError("Se requiere una malla y un shape activos")
    gx, gy = load_grid_xy(storage, grid)
    poly = load_polygon(storage.abs(shape.polygon_path))
    mask = shapely.contains_xy(poly, gx, gy)
    spec = grid_spec_from_points(gx, gy)
    n_valid = int(mask.sum())
    total = n_valid * len(deps)

    results: dict[int, tuple[np.ndarray, object]] = {}
    offset = 0
    for dep in deps:
        values = yp_all if dep.source == "predicted" else y_all
        base = offset

        def cb(done, _t, base=base):
            progress_cb(base + done, total)

        res = krige_blocks(xs, ys, values, gx, gy, mask=mask, variogram_model=dep.variogram_model,
                           nlags=dep.nlags, block_size=dep.block_size, progress_cb=cb,
                           should_cancel=should_cancel)
        offset += n_valid
        ddir = storage.path("kriging", str(dep.id))
        ddir.mkdir(parents=True, exist_ok=True)
        np.save(ddir / "z.npy", res.z)
        np.save(ddir / "ss.npy", res.ss)
        dep.z_path = storage.rel(ddir / "z.npy")
        dep.ss_path = storage.rel(ddir / "ss.npy")
        dep.variogram_json = json_dumps(res.variogram)
        results[dep.id] = (res.z, ddir)

    zs = [z for z, _ in results.values()]
    vmin = float(min(np.nanmin(z) for z in zs))
    vmax = float(max(np.nanmax(z) for z in zs))
    for dep in deps:
        z, ddir = results[dep.id]
        rgba = matrix_to_rgba(points_to_matrix(gx, gy, z, spec), vmin, vmax)
        info = export_all(rgba, spec, ddir, name=dep.title or project.name)
        dep.png_path = storage.rel(ddir / info["png"])
        dep.tif3857_path = storage.rel(ddir / info["tif3857"])
        dep.tif4326_path = storage.rel(ddir / info["tif4326"])
        dep.kmz_path = storage.rel(ddir / info["kmz"])
        dep.bounds_4326_json = json_dumps(info["bounds_4326"])
        dep.bounds_3857_json = json_dumps(info["bounds_3857"])
        dep.width, dep.height = info["width"], info["height"]
        dep.vmin, dep.vmax = vmin, vmax
        dep.status = "done"
        dep.error_msg = None
    advance_phase(project, "despliegue")
    return {"deployment_ids": [d.id for d in deps], "vmin": vmin, "vmax": vmax}
