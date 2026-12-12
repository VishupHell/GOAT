"""Opaque Bearer sessions: only a SHA-256 digest is stored in the database."""

import hashlib
import secrets
from datetime import timedelta

from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db
from .models import AuthSession, User, utcnow
from .routes import get_json, require_str

bp = Blueprint("auth", __name__)
PUBLIC = {"api.health", "api.openapi_spec", "api.swagger_ui", "api.create_user", "auth.login"}
# Equal password work for known and unknown usernames.
DUMMY_HASH = generate_password_hash(secrets.token_hex(32))


def authenticate():
    if request.endpoint is None or request.endpoint in PUBLIC:
        return
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or len(token) != 64:
        abort(401, "Требуется действующая Bearer-сессия")
    session = db.session.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == hashlib.sha256(token.encode()).hexdigest(),
            AuthSession.expires_at > utcnow(),
        )
    )
    if session is None:
        abort(401, "Требуется действующая Bearer-сессия")
    g.auth_session = session
    g.user = session.user


@bp.post("/login")
def login():
    data = get_json()
    username = require_str(data, "username")
    password = data.get("password")
    if len(username) > 64 or not isinstance(password, str) or not 12 <= len(password) <= 128:
        abort(401, "Неверное имя или пароль")
    user = db.session.scalar(select(User).where(User.username == username))
    valid = check_password_hash(user.password_hash if user else DUMMY_HASH, password)
    if user is None or not valid:
        abort(401, "Неверное имя или пароль")
    token = secrets.token_hex(32)
    db.session.add(AuthSession(
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        user_id=user.id,
        expires_at=utcnow() + timedelta(hours=8),
    ))
    db.session.commit()
    response = jsonify(token=token, token_type="Bearer", expires_in=28800)
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.post("/logout")
def logout():
    db.session.delete(g.auth_session)
    db.session.commit()
    return "", 204
