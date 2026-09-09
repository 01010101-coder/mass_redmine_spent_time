from datetime import datetime

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import ProfileForm
from app.models import User
from app.redmine.connection_status import mark_redmine_connection_success
from app.redmine.client import REDMINE_CONNECTION_ERROR_MESSAGE, verify_current_user
from app.redmine.activities import ACTIVITY_SYNC_ERROR_MESSAGE, sync_activities_for_base_url


profile_bp = Blueprint("profile", __name__, url_prefix="/profile")

PROFILE_SUCCESS_MESSAGE = "Данные профиля успешно сохранены"


def _profile_form_from_user(user: User) -> ProfileForm:
    form = ProfileForm()
    form.login.data = user.login
    form.password_old.data = ""
    form.password_new.data = ""
    form.redmine_api.data = ""
    form.redmine_base_url.data = user.redmine_base_url or ""
    return form


def _clear_redmine_connection_status(user: User) -> None:
    user.redmine_connection_ok = None
    user.redmine_connection_checked_at = None
    user.redmine_connection_error_code = None


def _wants_redmine_api_clear(
    *,
    login_changed: bool,
    password_old: str,
    password_new: str,
    redmine_api: str,
    has_redmine_api_key: bool,
) -> bool:
    return (
        not redmine_api
        and bool(password_old)
        and not password_new
        and not login_changed
        and has_redmine_api_key
    )


def _process_profile_update(form: ProfileForm, user: User) -> tuple[bool, int, bool]:
    new_login = form.login.data.strip()
    password_old = form.password_old.data or ""
    password_new = form.password_new.data or ""
    redmine_api = form.redmine_api.data or ""
    redmine_base_url = (form.redmine_base_url.data or "").strip()

    login_changed = new_login != user.login
    password_change_requested = bool(password_new)
    redmine_api_set_requested = bool(redmine_api)
    redmine_api_clear_requested = _wants_redmine_api_clear(
        login_changed=login_changed,
        password_old=password_old,
        password_new=password_new,
        redmine_api=redmine_api,
        has_redmine_api_key=user.has_redmine_api_key,
    )
    current_redmine_api = user.get_redmine_api_key() or ""
    redmine_api_change_requested = False
    if redmine_api_set_requested and redmine_api != current_redmine_api:
        redmine_api_change_requested = True
    elif redmine_api_clear_requested:
        redmine_api_change_requested = True
    base_url_changed = redmine_base_url != (user.redmine_base_url or "")
    sensitive_change_requested = password_change_requested or redmine_api_change_requested
    redmine_settings_changed = redmine_api_change_requested or base_url_changed

    if not login_changed and not sensitive_change_requested and not base_url_changed:
        flash(PROFILE_SUCCESS_MESSAGE, "success")
        return True, 200, False

    if sensitive_change_requested:
        if not user.check_password(password_old):
            flash("Текущий пароль указан неверно", "error")
            return False, 422, False

    if login_changed:
        if User.query.filter(User.login == new_login, User.id != user.id).first():
            flash("Логин уже занят", "error")
            return False, 422, False
        user.login = new_login

    if password_change_requested:
        if len(password_new) < 8:
            flash("Новый пароль должен быть не короче 8 символов", "error")
            return False, 422, False
        user.set_password(password_new)

    if redmine_api_set_requested:
        user.set_redmine_api_key(redmine_api)
    elif redmine_api_clear_requested:
        user.set_redmine_api_key(None)

    if base_url_changed:
        user.redmine_base_url = redmine_base_url or None

    if redmine_api_clear_requested or (base_url_changed and not redmine_base_url):
        _clear_redmine_connection_status(user)

    db.session.commit()
    flash(PROFILE_SUCCESS_MESSAGE, "success")
    return True, 200, redmine_settings_changed


def _apply_redmine_validation_result(user: User, result) -> None:
    user.redmine_connection_checked_at = datetime.utcnow()
    if result.ok:
        user.redmine_connection_ok = True
        user.redmine_connection_error_code = None
    else:
        user.redmine_connection_ok = False
        user.redmine_connection_error_code = result.error_code


def _maybe_sync_activities(user: User) -> None:
    base_url = (user.redmine_base_url or "").strip()
    if not base_url:
        return
    api_key = user.get_redmine_api_key()
    if not api_key:
        return
    result = sync_activities_for_base_url(api_key, base_url)
    if not result.ok:
        flash(ACTIVITY_SYNC_ERROR_MESSAGE, "error")
        return
    if mark_redmine_connection_success(user):
        db.session.commit()


@profile_bp.route("/", methods=["GET", "POST"])
@login_required
def index():
    form = ProfileForm()
    trigger_redmine_validation = False

    if request.method == "GET":
        form.login.data = current_user.login
        form.redmine_base_url.data = current_user.redmine_base_url or ""

    if form.validate_on_submit():
        success, status_code, trigger_redmine_validation = _process_profile_update(
            form, current_user
        )
        if success:
            _maybe_sync_activities(current_user)
            return render_template(
                "profile/index.html",
                form=_profile_form_from_user(current_user),
                has_redmine_api_key=current_user.has_redmine_api_key,
                has_redmine_base_url=current_user.has_redmine_base_url,
                trigger_redmine_validation=trigger_redmine_validation,
            )
        return render_template(
            "profile/index.html",
            form=form,
            has_redmine_api_key=current_user.has_redmine_api_key,
            has_redmine_base_url=current_user.has_redmine_base_url,
            trigger_redmine_validation=False,
        ), status_code

    if form.is_submitted() and not form.validate():
        return render_template(
            "profile/index.html",
            form=form,
            has_redmine_api_key=current_user.has_redmine_api_key,
            has_redmine_base_url=current_user.has_redmine_base_url,
            trigger_redmine_validation=False,
        ), 422

    return render_template(
        "profile/index.html",
        form=form,
        has_redmine_api_key=current_user.has_redmine_api_key,
        has_redmine_base_url=current_user.has_redmine_base_url,
        trigger_redmine_validation=trigger_redmine_validation,
    )


@profile_bp.route("/validate-redmine-connection", methods=["POST"])
@login_required
def validate_redmine_connection():
    user = current_user
    if not user.has_redmine_api_key or not user.has_redmine_base_url:
        return jsonify(
            {
                "ok": False,
                "error_target": None,
                "error_code": "incomplete",
                "message": REDMINE_CONNECTION_ERROR_MESSAGE,
            }
        ), 400

    api_key = user.get_redmine_api_key()
    base_url = user.redmine_base_url or ""
    if not api_key:
        return jsonify(
            {
                "ok": False,
                "error_target": "redmine_api",
                "error_code": "unauthorized",
                "message": REDMINE_CONNECTION_ERROR_MESSAGE,
            }
        ), 200

    result = verify_current_user(api_key, base_url)
    _apply_redmine_validation_result(user, result)
    db.session.commit()

    return jsonify(result.to_dict()), 200


@profile_bp.route("/<login>", methods=["GET"])
@login_required
def index_by_login(login: str):
    if login != current_user.login:
        abort(403)
    return redirect(url_for("profile.index"))
