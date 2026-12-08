"""Malla de puntos -> matriz raster (ny, nx) y RGBA. Fila 0 = norte; columna 0 = oeste."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from rasterio.transform import from_origin

from .colors import colorize
from .grid import detect_spacing


@dataclass(frozen=True)
class GridSpec:
    """xmin/ymax = CENTRO del primer píxel (esquina superior izquierda)."""

    xmin: float
    ymax: float
    dx: float
    dy: float
    nx: int
    ny: int

    @property
    def bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) bordes exteriores."""
        west = self.xmin - self.dx / 2
        south = self.ymax - (self.ny - 1) * self.dy - self.dy / 2
        east = self.xmin + (self.nx - 1) * self.dx + self.dx / 2
        north = self.ymax + self.dy / 2
        return (west, south, east, north)

    @property
    def transform(self):
        return from_origin(self.xmin - self.dx / 2, self.ymax + self.dy / 2, self.dx, self.dy)


def grid_spec_from_points(x, y) -> GridSpec:
    sp = detect_spacing(x, y)
    return GridSpec(xmin=sp["xmin"], ymax=sp["ymax"], dx=sp["dx"], dy=sp["dy"],
                    nx=sp["nx"], ny=sp["ny"])


def points_to_matrix(x, y, values, spec: GridSpec) -> np.ndarray:
    x = np.asarray(x, dtype=np.float64).ravel()
    y = np.asarray(y, dtype=np.float64).ravel()
    v = np.asarray(values, dtype=np.float64).ravel()
    col = np.rint((x - spec.xmin) / spec.dx).astype(np.int64)
    row = np.rint((spec.ymax - y) / spec.dy).astype(np.int64)
    if col.size and (col.min() < 0 or col.max() >= spec.nx or row.min() < 0 or row.max() >= spec.ny):
        raise ValueError("Hay puntos fuera de la rejilla del raster")
    mat = np.full((spec.ny, spec.nx), np.nan, dtype=np.float64)
    mat[row, col] = v
    return mat


def matrix_to_rgba(mat, vmin: float, vmax: float) -> np.ndarray:
    return colorize(mat, vmin, vmax)
