from flask import Blueprint, g, jsonify

from ..auth import require_auth

bp = Blueprint("health", __name__)


@bp.get("/health")
def health():
    return jsonify(status="ok")


@bp.get("/me")
@require_auth
def me():
    return jsonify(id=g.user.get("id"), email=g.user.get("email"))
