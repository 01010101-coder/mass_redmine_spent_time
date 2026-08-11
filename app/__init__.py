from flask import Flask, abort, redirect, request, url_for
from flask_login import current_user

from config import Config

from app.cli import init_db_command, seed_admin_command
from app.db_upgrade import upgrade_schema
from app.extensions import csrf, db, login_manager
from app.models import User


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        # AICODE-NOTE: GET/HEAD в веб-интерфейсе всегда ведут на страницу входа.
        if request.method in {"GET", "HEAD"}:
            return redirect(url_for("auth.login", next=request.url))
        return "Требуется аутентификация", 401

    @app.before_request
    def enforce_password_change():
        # AICODE-NOTE: До смены пароля закрываем все защищенные разделы, кроме формы смены пароля.
        if not current_user.is_authenticated:
            return None
        if not current_user.must_change_password:
            return None

        allowed_endpoints = {"auth.change_password", "auth.logout", "static"}

        if request.endpoint in allowed_endpoints or request.endpoint is None:
            return None
        abort(403)

    from app.auth.routes import auth_bp
    from app.admin.routes import admin_bp
    from app.main.routes import main_bp
    from app.profile.routes import profile_bp
    from app.directories.routes import directories_bp
    from app.tasks.routes import tasks_bp
    from app.time_tracking.routes import time_tracking_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(profile_bp)
    app.register_blueprint(directories_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(time_tracking_bp)

    app.cli.add_command(init_db_command)
    app.cli.add_command(seed_admin_command)

    with app.app_context():
        db.create_all()
        upgrade_schema()

    return app
