"""Preparación de datos: nulos, outliers, escalador (dentro del Pipeline) y partición."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, Normalizer, StandardScaler

from .estimators import KSVR
from .kernels import canonical_name

NULL_STRATEGIES = ("drop", "mean", "median")
OUTLIER_STRATEGIES = ("none", "iqr", "zscore")
SCALER_NAMES = ("none", "standard", "minmax", "normalizer")


@dataclass
class PrepConfig:
    target_col: str
    feature_cols: list[str] = field(default_factory=list)
    null_strategy: str = "drop"
    outlier_strategy: str = "none"
    test_size: float = 0.2
    random_state: int = 2025


def _validate(df: pd.DataFrame, cfg: PrepConfig) -> None:
    if cfg.target_col in cfg.feature_cols:
        raise ValueError("El objetivo no puede estar entre las variables predictoras.")
    if not cfg.feature_cols:
        raise ValueError("Seleccione al menos una variable predictora.")
    if len(set(cfg.feature_cols)) != len(cfg.feature_cols):
        raise ValueError("Hay variables predictoras duplicadas.")
    cols = [cfg.target_col, *cfg.feature_cols]
    faltan = [c for c in cols if c not in df.columns]
    if faltan:
        raise ValueError("Columnas inexistentes: " + ", ".join(faltan))
    no_num = [c for c in cols if not pd.api.types.is_numeric_dtype(df[c])]
    if no_num:
        raise ValueError("Columnas no numéricas: " + ", ".join(no_num))
    if cfg.null_strategy not in NULL_STRATEGIES:
        raise ValueError(f"Estrategia de nulos desconocida: {cfg.null_strategy}")
    if cfg.outlier_strategy not in OUTLIER_STRATEGIES:
        raise ValueError(f"Estrategia de outliers desconocida: {cfg.outlier_strategy}")
    if not 0.0 < cfg.test_size < 1.0:
        raise ValueError("test_size debe estar entre 0 y 1")


def clean_frame(df: pd.DataFrame, cfg: PrepConfig) -> tuple[pd.DataFrame, dict]:
    """Limpia nulos y outliers. Devuelve (df con columnas objetivo+features+_idx, estadísticas)."""
    _validate(df, cfg)
    cols = [cfg.target_col, *cfg.feature_cols]
    n_before = len(df)

    work = df[cols].astype(float).reset_index(drop=True)
    work["_idx"] = np.asarray(df.index)

    null_mask = work[cols].isna().any(axis=1)
    n_rows_with_null = int(null_mask.sum())
    if cfg.null_strategy == "drop":
        work = work.loc[~null_mask]
        n_null_removed = n_rows_with_null
    else:
        fill = work[cols].mean() if cfg.null_strategy == "mean" else work[cols].median()
        work[cols] = work[cols].fillna(fill)
        n_null_removed = 0
    work = work.reset_index(drop=True)
    n_mid = len(work)

    keep = np.ones(len(work), dtype=bool)
    if cfg.outlier_strategy == "iqr":
        for c in cols:
            q1, q3 = work[c].quantile(0.25), work[c].quantile(0.75)
            iqr = q3 - q1
            keep &= ((work[c] >= q1 - 1.5 * iqr) & (work[c] <= q3 + 1.5 * iqr)).to_numpy()
    elif cfg.outlier_strategy == "zscore":
        for c in cols:
            sd = work[c].std(ddof=0)
            if sd > 0:
                z = (work[c] - work[c].mean()) / sd
                keep &= (z.abs() <= 3).to_numpy()
    work = work.loc[keep].reset_index(drop=True)
    n_outliers = n_mid - len(work)

    stats = {
        "n_before": int(n_before),
        "n_after": int(len(work)),
        "n_null_removed": int(n_null_removed),
        "n_outliers_removed": int(n_outliers),
    }
    return work, stats


def make_scaler(name: str):
    if name == "standard":
        return StandardScaler()
    if name == "minmax":
        return MinMaxScaler()
    if name == "normalizer":
        return Normalizer()
    if name == "none":
        return None
    raise ValueError(f"Escalador desconocido: {name}")


def make_pipeline(scaler_name: str, kernel: str, **svr_params) -> Pipeline:
    """Pipeline con pasos estables 'scaler' (omitido si none) y 'svr'."""
    steps = []
    scaler = make_scaler(scaler_name)
    if scaler is not None:
        steps.append(("scaler", scaler))
    steps.append(("svr", KSVR(kernel=canonical_name(kernel), **svr_params)))
    return Pipeline(steps)


def split_data(df_clean: pd.DataFrame, cfg: PrepConfig) -> dict:
    feats = list(cfg.feature_cols)
    X = df_clean[feats].to_numpy(dtype=np.float64)
    y = df_clean[cfg.target_col].to_numpy(dtype=np.float64)
    idx = df_clean["_idx"].to_numpy()
    X_tr, X_te, y_tr, y_te, i_tr, i_te = train_test_split(
        X, y, idx, test_size=cfg.test_size, random_state=cfg.random_state
    )
    return {
        "X_train": X_tr,
        "X_test": X_te,
        "y_train": y_tr,
        "y_test": y_te,
        "idx_train": i_tr,
        "idx_test": i_te,
        "feature_names": np.array(feats, dtype=str),
    }


def prepare_dataset(df: pd.DataFrame, cfg: PrepConfig) -> tuple[dict, dict]:
    clean, stats = clean_frame(df, cfg)
    return split_data(clean, cfg), stats
