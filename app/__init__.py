from flask import Flask
from config import Config

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
from flask_login import LoginManager
from flask_mail import Mail

# ─────────────────────────────────────────────
# Global extension instances
# ─────────────────────────────────────────────
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
mail = Mail()


def create_app():
    """
    Application factory.
    Creates and configures the Flask app.
    """
    app = Flask(__name__)
    app.config.from_object(Config)

    # ─────────────────────────────────────────
    # Initialize extensions
    # ─────────────────────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    mail.init_app(app)

    CORS(
        app,
        resources={r"/*": {"origins": "*"}},
        supports_credentials=False
    )

    login_manager.init_app(app)
    login_manager.login_view = "main.login"

    # ─────────────────────────────────────────
    # Import models for Flask-Migrate
    # ─────────────────────────────────────────
    from .models import User

    # ─────────────────────────────────────────
    # Flask-Login user loader
    # ─────────────────────────────────────────
    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # ─────────────────────────────────────────
    # Register blueprints
    # ─────────────────────────────────────────
    from .routes import main
    app.register_blueprint(main)

    @app.context_processor
    def inject_theme():
        return{
            "THEME": {
                "lavender": "#2b2e4a",
                "rose": "#903749",
                "amber": "#f9b17a",
                "light": "#f5f5f5",
                "dark": "#1f1f1f"
            }
        }

    return app
