"""Authentication helpers for session-protected API routes."""

from functools import wraps

from flask import current_app, jsonify, session


def current_user_id():
    user_id = session.get("user_id")
    return user_id if isinstance(user_id, int) and not isinstance(user_id, bool) else None


def login_required(view):
    """Return HTTP 401 unless the request has an authenticated session."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if current_user_id() is None:
            return jsonify(
                {"success": False, "error": "Authentication required."}
            ), 401
        return view(*args, **kwargs)

    return wrapped


def database_path():
    return current_app.config["DATABASE_PATH"]
