"""KSVR: SVR de sklearn con kernels de Belanche.

Universidad Internacional de la RIOJA
Autor: Héctor Andrés Mora Paz (2019) V.1.0
Autor: Héctor Andrés Mora Paz (2023) V.2.0
License: GPL

Corrige el notebook: el parámetro `kernel` conserva su valor str (clone/get_params funcionan);
el kernel invocable se guarda en el atributo ajustado `kernel_fn_`.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.exceptions import NotFittedError
from sklearn.svm import SVR
from sklearn.utils.validation import check_array

from .kernels import SKLEARN_NATIVE, canonical_name, make_kernel

PREDICT_BLOCK = 5000

# Parámetros aplicables por kernel (la UI muestra solo estos campos).
PARAM_USAGE = {
    "triangle": ("gamma",),
    "rquadratic": ("coef0",),
    "hyperbolic": ("gamma", "coef0"),
    "polynomial": ("gamma", "degree"),
    "mrbf": ("gamma", "degree"),
    "radial_basic": ("gamma", "degree"),
    "canberra": ("gamma",),
    "truncated": ("gamma",),
    "chi2": ("gamma",),
    "chisq": (),
    "laplacian": ("gamma",),
    "sigmoid": ("gamma", "coef0"),
    "cosine": (),
    "rbf": ("gamma",),
    "linear": (),
    "poly": ("gamma", "degree", "coef0"),
}


class KSVR(RegressorMixin, BaseEstimator):
    """Regresor SVR con kernels propios. Solo asigna parámetros en __init__."""

    def __init__(self, kernel="rbf", degree=2, gamma="scale", coef0=0.0, tol=1e-3, C=1.0,
                 epsilon=0.1, shrinking=True, cache_size=200, verbose=False, max_iter=-1):
        self.kernel = kernel
        self.degree = degree
        self.gamma = gamma
        self.coef0 = coef0
        self.tol = tol
        self.C = C
        self.epsilon = epsilon
        self.shrinking = shrinking
        self.cache_size = cache_size
        self.verbose = verbose
        self.max_iter = max_iter

    def _resolve_gamma(self, X: np.ndarray) -> float:
        n_features = X.shape[1]
        g = self.gamma
        if isinstance(g, str):
            if g == "auto":
                return 1.0 / n_features
            if g == "scale":
                var = float(X.var())
                return 1.0 / (n_features * var) if var > 0 else 1.0 / n_features
            raise ValueError(f"gamma desconocido: {g}")
        return float(g)

    def fit(self, X, y, sample_weight=None):
        X = check_array(X, dtype=np.float64)
        y = np.asarray(y, dtype=np.float64).ravel()
        name = canonical_name(self.kernel)
        gamma_ = self._resolve_gamma(X)
        common = dict(C=self.C, epsilon=self.epsilon, tol=self.tol, shrinking=self.shrinking,
                      cache_size=self.cache_size, verbose=self.verbose, max_iter=self.max_iter)

        self.kernel_name_ = name
        self.gamma_ = gamma_
        self.n_features_in_ = X.shape[1]

        if name in SKLEARN_NATIVE:
            self.kernel_fn_ = None
            self.X_fit_ = None
            self.svr_ = SVR(kernel=name, degree=self.degree, gamma=self.gamma,
                            coef0=self.coef0, **common)
            self.svr_.fit(X, y, sample_weight=sample_weight)
        else:
            self.kernel_fn_ = make_kernel(name, gamma_, degree=self.degree, coef0=self.coef0)
            K = self.kernel_fn_(X, X)
            self.svr_ = SVR(kernel="precomputed", **common)
            self.svr_.fit(K, y, sample_weight=sample_weight)
            self.X_fit_ = X
        return self

    def predict(self, X) -> np.ndarray:
        if not hasattr(self, "svr_"):
            raise NotFittedError("El estimador KSVR no está ajustado.")
        X = check_array(X, dtype=np.float64)
        if self.kernel_fn_ is None:
            return self.svr_.predict(X)
        out = np.empty(X.shape[0], dtype=np.float64)
        for start in range(0, X.shape[0], PREDICT_BLOCK):
            Xb = X[start:start + PREDICT_BLOCK]
            out[start:start + PREDICT_BLOCK] = self.svr_.predict(self.kernel_fn_(Xb, self.X_fit_))
        return out
