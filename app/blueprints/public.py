"""Mapas publicados (/p/<slug>): sin autenticación, solo lectura y sin rutas de disco ni correos."""
from __future__ import annotations

from flask import Blueprint, abort, current_app, jsonify, render_template, send_file
from sqlalchemy import select

from ..extensions import db
from ..geo.colors import legend_stops
from ..models import Deployment, Shape
from ..storage import ProjectStorage

bp = Blueprint("public", __name__, url_prefix="/p")
FORMATS = {"png": "png_path", "tif3857": "tif3857_path", "tif4326": "tif4326_path", "kmz": "kmz_path"}


def _published(slug: str) -> Deployment:
    dep = db.session.execute(select(Deployment).where(Deployment.slug == slug)).scalars().first()
    if dep is None or not dep.published or dep.status != "done":
        abort(404)
    return dep


def _storage(dep: Deployment) -> ProjectStorage:
    return ProjectStorage.for_project(current_app.config["PROJECTS_DIR"], dep.project_id)


@bp.get("/<slug>")
def page(slug: str):
    dep = _published(slug)
    return render_template("public/map.html", dep=dep, legend=legend_stops(dep.vmin, dep.vmax),
                           maps_key=current_app.config.get("GOOGLE_MAPS_API_KEY", ""))


@bp.get("/<slug>/meta.json")
def meta(slug: str):
    dep = _published(slug)
    return jsonify({
        "title": dep.title, "description": dep.description, "units": dep.units,
        "vmin": dep.vmin, "vmax": dep.vmax, "bounds_4326": dep.bounds_4326,
        "legend": legend_stops(dep.vmin, dep.vmax),
        "downloads": [f for f, attr in FORMATS.items() if getattr(dep, attr)],
    })


@bp.get("/<slug>/overlay.png")
def overlay(slug: str):
    dep = _published(slug)
    resp = send_file(_storage(dep).abs(dep.png_path), mimetype="image/png")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@bp.get("/<slug>/geojson")
def geojson(slug: str):
    dep = _published(slug)
    shape = db.session.execute(select(Shape).where(Shape.project_id == dep.project_id,
                                                   Shape.is_active.is_(True))).scalars().first()
    if shape is None:
        abort(404)
    return send_file(_storage(dep).abs(shape.geojson_path), mimetype="application/json")


@bp.get("/<slug>/download/<fmt>")
def download(slug: str, fmt: str):
    if fmt not in FORMATS:
        abort(404)
    dep = _published(slug)
    rel = getattr(dep, FORMATS[fmt])
    if not rel:
        abort(404)
    return send_file(_storage(dep).abs(rel), as_attachment=True,
                     download_name=f"{slug}.{rel.rsplit('.', 1)[-1]}")

