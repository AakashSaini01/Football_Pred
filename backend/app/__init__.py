from flask import Flask, jsonify

from .config import Config


def create_app(config: Config | None = None) -> Flask:
    """App factory: lets tests pass their own config."""
    if config is None:
        from dotenv import load_dotenv

        load_dotenv()
        config = Config.from_env()

    app = Flask(__name__)
    app.config["APP_CONFIG"] = config

    from .routes import health

    app.register_blueprint(health.bp, url_prefix="/api")

    @app.errorhandler(404)
    def not_found(_):
        return jsonify(error="not_found"), 404

    return app
