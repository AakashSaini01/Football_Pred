from functools import wraps

import requests
from flask import current_app, g, jsonify, request


def require_auth(view):
    """Every data route uses this. The browser sends the Supabase session token
    as `Authorization: Bearer <token>`; we ask Supabase Auth whether it is valid."""

    @wraps(view)
    def wrapper(*args, **kwargs):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer ") or not header[7:].strip():
            return jsonify(error="login_required"), 401

        cfg = current_app.config["APP_CONFIG"]
        if not cfg.supabase_url or not cfg.supabase_anon_key:
            return jsonify(error="auth_not_configured"), 503

        try:
            resp = requests.get(
                f"{cfg.supabase_url}/auth/v1/user",
                headers={
                    "apikey": cfg.supabase_anon_key,
                    "Authorization": f"Bearer {header[7:].strip()}",
                },
                timeout=5,
            )
        except requests.RequestException:
            return jsonify(error="auth_unavailable"), 503

        if resp.status_code != 200:
            return jsonify(error="invalid_session"), 401

        g.user = resp.json()
        return view(*args, **kwargs)

    return wrapper
