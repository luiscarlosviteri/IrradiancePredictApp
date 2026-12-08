"""Configuración desde variables de entorno y .env (python-dotenv)."""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


class Config:
    DEBUG = _env_bool("DEBUG", False)
    TESTING = False
    SECRET_KEY = os.getenv("SECRET_KEY", "")
    JWT_SECRET = os.getenv("JWT_SECRET", "")
    JWT_EXPIRES_HOURS = _env_int("JWT_EXPIRES_HOURS", 8)
    JWT_ISSUER = os.getenv("JWT_ISSUER", "landsat-unir")
    COOKIE_SECURE = _env_bool("COOKIE_SECURE", not DEBUG)
    TRUST_PROXY = _env_bool("TRUST_PROXY", False)
    LOGIN_MAX_ATTEMPTS = _env_int("LOGIN_MAX_ATTEMPTS", 5)
    LOGIN_WINDOW_MIN = _env_int("LOGIN_WINDOW_MIN", 15)
    ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "").strip().lower()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
    DATABASE_URL = os.getenv("DATABASE_URL", "")
    MAX_UPLOAD_MB = _env_int("MAX_UPLOAD_MB", 50)
    MAX_CSV_MB = _env_int("MAX_CSV_MB", 20)
    JOB_EXECUTOR = os.getenv("JOB_EXECUTOR", "process").strip().lower()
    JOB_WORKERS = _env_int("JOB_WORKERS", 2)
    APP_NAME = os.getenv("APP_NAME", "UNIR · Landsat CRISP-DM")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)


class TestConfig(Config):
    TESTING = True
    DEBUG = True
    SECRET_KEY = "test-secret-key"
    JWT_SECRET = "x" * 40
    COOKIE_SECURE = False
    ADMIN_EMAIL = ""
    ADMIN_PASSWORD = ""
    GOOGLE_MAPS_API_KEY = ""
    DATABASE_URL = ""
    JOB_EXECUTOR = "thread"
    JOB_WORKERS = 2
