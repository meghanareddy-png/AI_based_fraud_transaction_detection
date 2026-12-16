"""Environment-based settings for the Flask application."""

import os
from datetime import timedelta
from pathlib import Path

from cachelib import FileSystemCache


PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _environment_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Config:
    """Application settings, overridable through environment variables."""

    MODEL_PATH = Path(
        os.environ.get(
            "FRAUD_MODEL_PATH",
            PROJECT_ROOT / "model" / "fraud_model.pkl",
        )
    )
    SCALER_PATH = Path(
        os.environ.get(
            "FRAUD_SCALER_PATH",
            PROJECT_ROOT / "model" / "scaler.pkl",
        )
    )
    MODEL_CONFIG_PATH = Path(
        os.environ.get(
            "FRAUD_MODEL_CONFIG_PATH",
            PROJECT_ROOT / "model" / "model_config.json",
        )
    )
    PRECISION_RECALL_PLOT_PATH = Path(
        os.environ.get(
            "FRAUD_PRECISION_RECALL_PLOT_PATH",
            PROJECT_ROOT / "plots" / "precision_recall_curve.png",
        )
    )
    DATABASE_PATH = Path(
        os.environ.get(
            "FRAUD_DATABASE_PATH",
            Path(__file__).resolve().parent / "instance" / "fraud_detection.db",
        )
    )
    SESSION_CACHE_DIR = Path(
        os.environ.get(
            "FRAUD_SESSION_DIR",
            Path(__file__).resolve().parent / "instance" / "sessions",
        )
    )
    SESSION_CACHELIB = FileSystemCache(
        cache_dir=str(SESSION_CACHE_DIR),
        threshold=500,
    )
    CORS_ALLOWED_ORIGINS = tuple(
        origin.strip()
        for origin in os.environ.get(
            "CORS_ALLOWED_ORIGINS",
            "http://localhost:3000,http://127.0.0.1:3000,"
            "http://localhost:5173,http://127.0.0.1:5173,"
            "http://localhost:5500,http://127.0.0.1:5500",
        ).split(",")
        if origin.strip()
    )
    MAX_CONTENT_LENGTH = 16 * 1024
    HOST = os.environ.get("FLASK_HOST", "127.0.0.1")
    PORT = int(os.environ.get("FLASK_PORT", "5000"))
    DEBUG = _environment_bool("FLASK_DEBUG", default=False)
    SECRET_KEY = os.environ.get("FRAUDLENS_SECRET_KEY")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = _environment_bool(
        "SESSION_COOKIE_SECURE",
        default=False,
    )
    SESSION_REFRESH_EACH_REQUEST = False
    PERMANENT_SESSION_LIFETIME = timedelta(days=30)
    WTF_CSRF_TIME_LIMIT = 3600
    WTF_CSRF_HEADERS = {"X-CSRFToken", "X-CSRF-Token"}
    RATELIMIT_ENABLED = True
    SESSION_TYPE = "cachelib"
    SESSION_ID_LENGTH = 32
