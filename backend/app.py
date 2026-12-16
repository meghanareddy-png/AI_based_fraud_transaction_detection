"""Flask application factory and local development server."""

from datetime import timedelta
from pathlib import Path

from cachelib import FileSystemCache
from flask import Flask, jsonify, request
from flask_session import Session
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException

from backend.config import Config
from backend.database import initialize_database
from backend.extensions import csrf, limiter
from backend.routes.auth import auth
from backend.routes.prediction import api
from backend.services.model_service import ModelService


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"


def _normalize_origins(origins):
    if isinstance(origins, str):
        origins = origins.split(",")
    return tuple(origin.strip() for origin in origins if origin.strip())


def create_app(config_overrides=None):
    """Create the API, load model artifacts, and prepare its database."""
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR),
        static_url_path="",
    )
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)
    if not app.config["SECRET_KEY"]:
        if app.config.get("TESTING"):
            app.config["SECRET_KEY"] = "fraudlens-test-only-secret"
        else:
            raise RuntimeError(
                "Set FRAUDLENS_SECRET_KEY in the environment before starting "
                "the backend."
            )
    app.config.setdefault(
        "PERMANENT_SESSION_LIFETIME",
        timedelta(days=30),
    )
    app.config["CORS_ALLOWED_ORIGINS"] = _normalize_origins(
        app.config["CORS_ALLOWED_ORIGINS"]
    )
    if not config_overrides or "SESSION_CACHELIB" not in config_overrides:
        session_cache_dir = Path(app.config["SESSION_CACHE_DIR"])
        session_cache_dir.mkdir(parents=True, exist_ok=True)
        app.config["SESSION_CACHELIB"] = FileSystemCache(
            cache_dir=str(session_cache_dir),
            threshold=500,
        )

    csrf.init_app(app)
    limiter.init_app(app)
    Session(app)
    model_service = ModelService(
        app.config["MODEL_PATH"],
        app.config["SCALER_PATH"],
        app.config["MODEL_CONFIG_PATH"],
    )
    app.extensions["model_service"] = model_service
    initialize_database(app.config["DATABASE_PATH"])
    app.register_blueprint(api)
    app.register_blueprint(auth)

    @app.get("/")
    def serve_dashboard():
        return app.send_static_file("index.html")

    @app.after_request
    def add_restricted_cors_headers(response):
        origin = request.headers.get("Origin")
        if origin in app.config["CORS_ALLOWED_ORIGINS"]:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.vary.add("Origin")
            response.headers["Access-Control-Allow-Methods"] = (
                "GET, POST, OPTIONS"
            )
            response.headers["Access-Control-Allow-Headers"] = (
                "Content-Type, X-CSRFToken, X-CSRF-Token"
            )
            response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy",
            "strict-origin-when-cross-origin",
        )
        if response.mimetype == "text/html":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self' https://cdn.jsdelivr.net; "
                "style-src 'self'; "
                "img-src 'self' data: blob:; "
                "connect-src 'self' http://127.0.0.1:5000 "
                "http://localhost:5000; "
                "object-src 'none'; base-uri 'self'; "
                "form-action 'self'; frame-ancestors 'none'"
            )
        else:
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; frame-ancestors 'none'",
            )
        response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        messages = {
            400: "Invalid request or malformed JSON.",
            404: "Endpoint not found.",
            405: "Method not allowed.",
            413: "Request body is too large.",
            415: "Content-Type must be application/json.",
        }
        return jsonify(
            {
                "success": False,
                "error": messages.get(error.code, "Request failed."),
            }
        ), error.code

    @app.errorhandler(CSRFError)
    def handle_csrf_error(_error):
        return jsonify(
            {"success": False, "error": "CSRF token is missing or invalid."}
        ), 400

    @app.errorhandler(Exception)
    def handle_unexpected_error(_error):
        app.logger.exception("Unhandled API error.")
        return jsonify(
            {
                "success": False,
                "error": "An internal server error occurred.",
            }
        ), 500

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(
        host=application.config["HOST"],
        port=application.config["PORT"],
        debug=application.config["DEBUG"],
    )
