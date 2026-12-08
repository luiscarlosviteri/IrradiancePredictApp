"""Fase 3: preparación versionada (nulos, outliers, partición) -> prep/<v>/data.npz."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sqlalchemy import func, select, update

from ..ml.prepare import PrepConfig, prepare_dataset, NULL_STRATEGIES, OUTLIER_STRATEGIES, SCALER_NAMES
from ..models import ColumnMapping, Dataset, Preparation
from . import activate_only, advance_phase, json_dumps, log_action, read_table


def active_dataset(session, project_id: int) -> Dataset | None:
    return session.execute(select(Dataset).where(Dataset.project_id == project_id,
                                                 Dataset.is_active.is_(True))).scalars().first()


def run_preparation(session, storage, project, payload: dict, user_email: str | None = None) -> Preparation:
    ds = active_dataset(session, project.id)
    if ds is None or ds.mapping is None or not ds.mapping.confirmed:
        raise ValueError("Confirme primero el mapeo del dataset activo (fase Datos)")
    mapping: ColumnMapping = ds.mapping
    features = [str(c) for c in (payload.get("feature_cols") or mapping.feature_cols)]
    target = mapping.target_col
    if not target:
        raise ValueError("El mapeo no define una variable objetivo")
    null_strategy = payload.get("null_strategy", "drop")
    outlier_strategy = payload.get("outlier_strategy", "none")
    scaler_name = payload.get("scaler_name", "none")
    if null_strategy not in NULL_STRATEGIES or outlier_strategy not in OUTLIER_STRATEGIES:
        raise ValueError("Estrategia de nulos u outliers no válida")
    if scaler_name not in SCALER_NAMES:
        raise ValueError("Escalador no válido")
    test_size = float(payload.get("test_size", 0.2))
    random_state = int(payload.get("random_state", 2025))

    import pandas as pd
    df = pd.read_csv(storage.path("data", "dataset_3857.csv"))
    cfg = PrepConfig(target_col=target, feature_cols=features, null_strategy=null_strategy,
                     outlier_strategy=outlier_strategy, test_size=test_size, random_state=random_state)
    arrays, stats = prepare_dataset(df, cfg)

    version = int(session.execute(select(func.coalesce(func.max(Preparation.version), 0))
                                  .where(Preparation.project_id == project.id)).scalar()) + 1
    vdir = storage.path("prep", str(version))
    vdir.mkdir(parents=True, exist_ok=True)
    data_path = vdir / "data.npz"
    np.savez(data_path, **arrays)

    prep = Preparation(project_id=project.id, version=version, target_col=target,
                       feature_cols_json=json_dumps(features), null_strategy=null_strategy,
                       outlier_strategy=outlier_strategy, scaler_name=scaler_name, test_size=test_size,
                       random_state=random_state, n_rows_before=stats["n_before"],
                       n_rows_after=stats["n_after"], n_train=int(len(arrays["y_train"])),
                       n_test=int(len(arrays["y_test"])), n_null_removed=stats["n_null_removed"],
                       n_outliers_removed=stats["n_outliers_removed"],
                       data_path=storage.rel(data_path), is_active=False)
    session.add(prep)
    session.flush()
    activate_only(session, Preparation, project.id, prep.id)
    advance_phase(project, "preparacion")
    log_action(session, project, user_email, "preparar_datos", f"versión {version}")
    return prep


def load_prep_arrays(storage, prep: Preparation) -> dict:
    with np.load(storage.abs(prep.data_path), allow_pickle=False) as npz:
        return {k: npz[k] for k in npz.files}


def active_preparation(session, project_id: int) -> Preparation | None:
    return session.execute(select(Preparation).where(Preparation.project_id == project_id,
                                                     Preparation.is_active.is_(True))).scalars().first()
