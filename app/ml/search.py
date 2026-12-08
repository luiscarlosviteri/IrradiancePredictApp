"""Búsqueda aleatoria de hiperparámetros (rejillas del notebook) e importación de resultados previos."""
from __future__ import annotations

import ast
import re
import time
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd
from sklearn.model_selection import ParameterSampler, cross_val_score

from .kernels import canonical_name
from .metrics import regression_metrics
from .prepare import make_pipeline, make_scaler

SCALER_LABELS = {"standard": "SScaler", "minmax": "MMScaler", "normalizer": "NMScaler"}
SCALER_FROM_LABEL = {v: k for k, v in SCALER_LABELS.items()}
NEEDS_NONNEG = {"chisq", "chi2"}

_C_RANGE = np.logspace(0, 5, 10).tolist()
_G_RANGE = np.logspace(-4, 4, 20).tolist()

DEFAULT_GRIDS: dict[str, dict[str, list]] = {
    "rquadratic": {"svr__kernel": ["rquadratic"], "svr__C": _C_RANGE,
                   "svr__coef0": _G_RANGE, "svr__gamma": ["auto"]},
    "rbf": {"svr__kernel": ["rbf"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
    "truncated": {"svr__kernel": ["truncated"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
    "canberra": {"svr__kernel": ["canberra"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
    "radial_basic": {"svr__kernel": ["radial_basic"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
    "triangle": {"svr__kernel": ["triangle"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
    "hyperbolic": {"svr__kernel": ["hyperbolic"], "svr__C": _C_RANGE, "svr__gamma": _G_RANGE},
}


class SearchCancelled(Exception):
    """La búsqueda fue cancelada por el usuario."""


def _py(value):
    if isinstance(value, (np.floating, float)):
        return float(value)
    if isinstance(value, (np.integer, int)) and not isinstance(value, bool):
        return int(value)
    return value


def _clean_params(params: dict) -> dict:
    return {k[len("svr__"):]: _py(v) for k, v in params.items()
            if k.startswith("svr__") and k != "svr__kernel"}


def _pair_valid(scaler_name: str, kernel: str, X_train: np.ndarray) -> tuple[bool, str]:
    if kernel not in NEEDS_NONNEG:
        return True, ""
    scaler = make_scaler(scaler_name)
    Xt = X_train if scaler is None else scaler.fit_transform(X_train)
    if np.nanmin(Xt) < 0:
        label = SCALER_LABELS.get(scaler_name, scaler_name)
        return False, f"{label} con {kernel} produce datos negativos"
    return True, ""


def run_random_search(X_train, y_train, X_test, y_test, scalers: list[str], kernels: list[str],
                      n_iter: int = 10, cv: int = 5, random_state: int = 2025,
                      grids: dict | None = None,
                      progress_cb: Callable[[int, int, str], None] | None = None,
                      should_cancel: Callable[[], bool] | None = None) -> list[dict]:
    """Búsqueda aleatoria por candidato con progreso y cancelación.

    Por cada par (escalador, kernel): muestrea n_iter candidatos, valida con cv-fold R²,
    reajusta el mejor en train y evalúa en test.
    """
    grids = DEFAULT_GRIDS if grids is None else grids
    X_train = np.asarray(X_train, dtype=np.float64)
    X_test = np.asarray(X_test, dtype=np.float64)
    y_train = np.asarray(y_train, dtype=np.float64)
    y_test = np.asarray(y_test, dtype=np.float64)

    pairs: list[tuple[str, str]] = []
    messages: list[str] = []
    for scaler_name in scalers:
        for kernel in kernels:
            kc = canonical_name(kernel)
            if kc not in grids:
                messages.append(f"Sin rejilla para {kc}")
                continue
            ok, why = _pair_valid(scaler_name, kc, X_train)
            if not ok:
                messages.append(f"Omitido: {why}")
                continue
            pairs.append((scaler_name, kc))

    total = len(pairs) * int(n_iter)
    if total == 0:
        raise ValueError("Ninguna combinación válida de escalador y kernel")
    if progress_cb:
        progress_cb(0, total, "; ".join(messages) or "Iniciando búsqueda")

    results: list[dict] = []
    done = 0
    for scaler_name, kc in pairs:
        candidates = list(ParameterSampler(grids[kc], n_iter=n_iter, random_state=random_state))
        cv_results: list[dict] = []
        best = None
        for cand in candidates:
            if should_cancel and should_cancel():
                raise SearchCancelled("Búsqueda cancelada")
            pipe = make_pipeline(scaler_name, kc).set_params(**cand)
            # error_score=nan: un fold que falla (p. ej. chi con valores negativos) no detiene la búsqueda
            scores = cross_val_score(pipe, X_train, y_train, cv=cv, scoring="r2",
                                     n_jobs=1, error_score=np.nan)
            finite = scores[np.isfinite(scores)]
            valid = finite.size == scores.size
            mean = float(np.mean(finite)) if finite.size else float("nan")
            std = float(np.std(finite)) if finite.size else float("nan")
            cv_results.append({"params": _clean_params(cand),
                               "mean": mean if valid else None, "std": std if valid else None})
            if valid and (best is None or mean > best[0]):
                best = (mean, std, cand)
            done += 1
            if progress_cb:
                progress_cb(done, total, f"{SCALER_LABELS.get(scaler_name, scaler_name)} · {kc}: {done}/{total}")

        if best is None:
            if progress_cb:
                progress_cb(done, total, f"Omitido: {SCALER_LABELS.get(scaler_name, scaler_name)} · {kc} sin candidatos válidos")
            continue
        best_mean, best_std, best_cand = best
        final = make_pipeline(scaler_name, kc).set_params(**best_cand)
        t0 = time.perf_counter()
        final.fit(X_train, y_train)
        fit_seconds = time.perf_counter() - t0
        try:
            metrics = regression_metrics(y_test, final.predict(X_test))
        except ValueError as exc:
            if progress_cb:
                progress_cb(done, total, f"Omitido en test: {SCALER_LABELS.get(scaler_name, scaler_name)} · {kc} ({exc})")
            continue
        results.append({
            "scaler_name": scaler_name,
            "kernel": kc,
            "params": _clean_params(best_cand),
            "cv_mean": best_mean,
            "cv_std": best_std,
            **metrics,
            "fit_seconds": float(fit_seconds),
            "cv_results": cv_results,
        })
    return results


_NP_CALL = re.compile(r"np\.(?:float|int)\d*\((.*?)\)")


def parse_best_param(text) -> dict:
    """Parser seguro de best_param (p. ej. con np.float64(...)). Nunca usa eval."""
    s = _NP_CALL.sub(r"\1", str(text))
    value = ast.literal_eval(s)
    if not isinstance(value, dict):
        raise ValueError("best_param no es un diccionario")
    return value


def import_search_csv(path_or_df) -> list[dict]:
    """Lee regresor_search.csv del notebook. Devuelve una dict por fila."""
    if isinstance(path_or_df, pd.DataFrame):
        df = path_or_df
    else:
        df = pd.read_csv(Path(path_or_df))
    df = df.loc[:, ~df.columns.astype(str).str.startswith("Unnamed")]
    rows: list[dict] = []
    for rec in df.to_dict("records"):
        label = str(rec["Scaler"]).strip()
        if label not in SCALER_FROM_LABEL:
            raise ValueError(f"Escalador desconocido en el CSV: {label}")
        bp = parse_best_param(rec["best_param"])
        kernel = canonical_name(bp.get("svr__kernel", rec["kernel"]))
        params = {k[len("svr__"):]: _py(v) for k, v in bp.items()
                  if k.startswith("svr__") and k != "svr__kernel"}
        rows.append({
            "scaler_name": SCALER_FROM_LABEL[label],
            "kernel": kernel,
            "params": params,
            "cv_mean": float(rec["mean_test_score"]),
            "cv_std": float(rec["std_test_score"]),
            "r2": float(rec["score"]),
        })
    return rows
