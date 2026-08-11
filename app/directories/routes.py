from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import Activity
from app.redmine.activities import set_default_activity, validate_default_activities_for_base_url
from app.redmine.client import normalize_base_url


directories_bp = Blueprint("directories", __name__, url_prefix="/directories")

DEFAULT_ACTIVITY_CONFLICT_MESSAGE = (
    "Для одного Base URL может быть только одна activity по умолчанию"
)


def _user_can_access_activity(activity: Activity) -> bool:
    if current_user.is_admin:
        return True
    user_base_url = normalize_base_url(current_user.redmine_base_url or "")
    if not user_base_url:
        return False
    return activity.base_url == user_base_url


def _activities_for_current_user() -> list[Activity]:
    if current_user.is_admin:
        return Activity.query.order_by(Activity.base_url, Activity.redmine_id).all()
    user_base_url = normalize_base_url(current_user.redmine_base_url or "")
    if not user_base_url:
        return []
    return (
        Activity.query.filter_by(base_url=user_base_url)
        .order_by(Activity.redmine_id)
        .all()
    )


@directories_bp.route("/", methods=["GET"])
@login_required
def index():
    return render_template("directories/index.html")


@directories_bp.route("/activities", methods=["GET", "POST"])
@login_required
def activities():
    if request.method == "POST":
        default_ids = [
            int(value)
            for value in request.form.getlist("default_activity_id")
        ]
        if default_ids:
            selected = Activity.query.filter(Activity.id.in_(default_ids)).all()
            base_urls = {activity.base_url for activity in selected}
            for base_url in base_urls:
                defaults_for_base = [
                    activity for activity in selected
                    if activity.base_url == base_url
                ]
                if len(defaults_for_base) > 1:
                    flash(DEFAULT_ACTIVITY_CONFLICT_MESSAGE, "error")
                    return render_template(
                        "directories/activities.html",
                        activities=_activities_for_current_user(),
                        show_base_url_column=current_user.is_admin,
                    ), 422

            for activity in selected:
                if not _user_can_access_activity(activity):
                    abort(403)
                set_default_activity(activity)

            for activity in _activities_for_current_user():
                if activity.id not in default_ids and _user_can_access_activity(activity):
                    activity.is_default = False
            db.session.commit()
            return redirect(url_for("directories.activities"))

        for base_url in {
            activity.base_url for activity in _activities_for_current_user()
        }:
            if not validate_default_activities_for_base_url(base_url):
                flash(DEFAULT_ACTIVITY_CONFLICT_MESSAGE, "error")
                return render_template(
                    "directories/activities.html",
                    activities=_activities_for_current_user(),
                    show_base_url_column=current_user.is_admin,
                ), 422

    return render_template(
        "directories/activities.html",
        activities=_activities_for_current_user(),
        show_base_url_column=current_user.is_admin,
    )


@directories_bp.route("/activities/<int:activity_id>/set-default", methods=["POST"])
@login_required
def set_activity_default(activity_id: int):
    activity = db.session.get(Activity, activity_id)
    if activity is None:
        abort(404)
    if not _user_can_access_activity(activity):
        abort(403)

    set_default_activity(activity)
    return redirect(url_for("directories.activities"))
