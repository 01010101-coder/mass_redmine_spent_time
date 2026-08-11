from flask import Blueprint, render_template
from flask_login import current_user, login_required

from app.time_tracking.process_services import list_user_processes


main_bp = Blueprint("main", __name__)


@main_bp.route("/", methods=["GET"])
@login_required
def index():
    # AICODE-NOTE: Предупреждение на главной показываем, если в профиле не заполнен api ключ или base url.
    show_redmine_connection_warning = (
        current_user.has_redmine_profile_settings
        and current_user.redmine_connection_ok is False
    )
    processes = list_user_processes(current_user.id)
    return render_template(
        "main/index.html",
        show_profile_setup_warning=not current_user.has_redmine_profile_settings,
        show_redmine_connection_warning=show_redmine_connection_warning,
        processes=processes,
    )
