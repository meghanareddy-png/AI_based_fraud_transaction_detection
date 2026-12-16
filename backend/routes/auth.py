"""Registration and session endpoints."""

import re
import sqlite3

from flask import Blueprint, current_app, jsonify, request, session
from flask_wtf.csrf import generate_csrf
from werkzeug.security import check_password_hash, generate_password_hash

from backend import database
from backend.extensions import limiter


auth = Blueprint("auth", __name__, url_prefix="/auth")
EMAIL_PATTERN = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 128


def _json_object():
    if not request.is_json:
        return None
    payload = request.get_json(silent=True)
    return payload if isinstance(payload, dict) else None


@auth.get("/csrf")
def csrf_token():
    return jsonify({"success": True, "csrf_token": generate_csrf()})


@auth.get("/session")
def session_status():
    user_id = session.get("user_id")
    if not isinstance(user_id, int) or isinstance(user_id, bool):
        return jsonify({"success": True, "authenticated": False})

    user = database.get_user_by_id(
        current_app.config["DATABASE_PATH"],
        user_id,
    )
    if user is None:
        session.clear()
        return jsonify({"success": True, "authenticated": False})
    return jsonify({"success": True, "authenticated": True, "user": user})


@auth.post("/register")
@limiter.limit("3 per hour")
def register():
    payload = _json_object()
    if payload is None:
        return jsonify(
            {"success": False, "error": "A JSON object is required."}
        ), 400
    if set(payload) != {"full_name", "email", "password"}:
        return jsonify(
            {
                "success": False,
                "error": "Provide only full_name, email, and password.",
            }
        ), 400

    full_name = payload["full_name"]
    email = payload["email"]
    password = payload["password"]
    if not isinstance(full_name, str) or not 1 <= len(full_name.strip()) <= 80:
        return jsonify(
            {"success": False, "error": "Name must be 1-80 characters."}
        ), 400
    if any(ord(character) < 32 for character in full_name):
        return jsonify(
            {"success": False, "error": "Name contains invalid characters."}
        ), 400
    if not isinstance(email, str) or len(email.strip()) > 254:
        return jsonify({"success": False, "error": "Enter a valid email address."}), 400
    email = email.strip().lower()
    if not EMAIL_PATTERN.fullmatch(email):
        return jsonify({"success": False, "error": "Enter a valid email address."}), 400
    if (
        not isinstance(password, str)
        or not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH
    ):
        return jsonify(
            {
                "success": False,
                "error": "Password must be 12-128 characters long.",
            }
        ), 400

    try:
        database.create_user(
            current_app.config["DATABASE_PATH"],
            full_name.strip(),
            email,
            generate_password_hash(password),
        )
    except sqlite3.IntegrityError:
        return jsonify(
            {"success": False, "error": "An account with that email already exists."}
        ), 409

    return jsonify(
        {
            "success": True,
            "message": (
                "Account created. You can now sign in. Email verification "
                "is not configured for this local application."
            ),
        }
    ), 201


@auth.post("/login")
@limiter.limit("5 per minute")
def login():
    payload = _json_object()
    if payload is None or not {"email", "password"}.issubset(payload):
        return jsonify(
            {
                "success": False,
                "error": "Provide email and password as a JSON object.",
            }
        ), 400
    if set(payload) - {"email", "password", "remember"}:
        return jsonify(
            {"success": False, "error": "Unexpected login fields."}
        ), 400

    email = payload["email"]
    password = payload["password"]
    remember = payload.get("remember", False)
    if (
        not isinstance(email, str)
        or not isinstance(password, str)
        or not isinstance(remember, bool)
    ):
        return jsonify(
            {"success": False, "error": "Invalid login values."}
        ), 400

    user = database.get_user_by_email(
        current_app.config["DATABASE_PATH"],
        email.strip().lower(),
    )
    if user is None or not check_password_hash(user["password_hash"], password):
        return jsonify(
            {"success": False, "error": "Email or password is incorrect."}
        ), 401

    session.clear()
    current_app.session_interface.regenerate(session)
    session["user_id"] = user["id"]
    session["full_name"] = user["full_name"]
    session.permanent = remember
    return jsonify(
        {
            "success": True,
            "message": "Signed in successfully.",
            "user": {
                "id": user["id"],
                "full_name": user["full_name"],
                "email": user["email"],
            },
        }
    )


@auth.post("/logout")
def logout():
    if not isinstance(session.get("user_id"), int):
        return jsonify(
            {"success": False, "error": "Authentication required."}
        ), 401
    session.clear()
    return jsonify({"success": True, "message": "Signed out successfully."})
