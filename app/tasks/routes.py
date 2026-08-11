from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.forms import TaskAliasForm, TaskForm
from app.models import Activity, Task, TaskAlias
from app.redmine.client import normalize_base_url
from app.tasks.services import (
    lookup_redmine_issue,
    parse_hours,
    user_owns_task,
)


tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")


def _activities_for_current_user() -> list[Activity]:
    user_base_url = normalize_base_url(current_user.redmine_base_url or "")
    if not user_base_url:
        return Activity.query.filter_by(is_active=True).order_by(Activity.redmine_id).all()
    return (
        Activity.query.filter_by(base_url=user_base_url, is_active=True)
        .order_by(Activity.redmine_id)
        .all()
    )


def _populate_activity_choices(form: TaskForm) -> None:
    activities = _activities_for_current_user()
    form.activity_id.choices = [(activity.id, activity.name) for activity in activities]


def _preselect_activity_for_create(form: TaskForm) -> None:
    activities = _activities_for_current_user()
    form.activity_id.choices = [(activity.id, activity.name) for activity in activities]
    # AICODE-NOTE: На форме создания Activity = is_default, иначе первая из списка.
    selected = next((activity for activity in activities if activity.is_default), None)
    if selected is None and activities:
        selected = activities[0]
    if selected is not None:
        form.activity_id.data = selected.id


def _get_owned_task(task_id: int) -> Task:
    task = db.session.get(Task, task_id)
    if not user_owns_task(current_user, task):
        abort(404)
    return task


def _render_task_form(
    form: TaskForm,
    *,
    form_action: str,
    cancel_url: str,
    hours_validation: str | None = None,
    redmine_error: str | None = None,
    status_code: int = 200,
):
    return (
        render_template(
            "tasks/form.html",
            form=form,
            form_action=form_action,
            cancel_url=cancel_url,
            hours_validation=hours_validation,
            redmine_error=redmine_error,
        ),
        status_code,
    )


@tasks_bp.route("/", methods=["GET"])
@login_required
def index():
    tasks = (
        Task.query.filter_by(user_id=current_user.id)
        .order_by(Task.created_at.desc())
        .all()
    )
    return render_template("tasks/index.html", tasks=tasks)


@tasks_bp.route("/new", methods=["GET"])
@login_required
def new():
    form = TaskForm()
    _preselect_activity_for_create(form)
    return render_template(
        "tasks/form.html",
        form=form,
        form_action=url_for("tasks.create"),
        cancel_url=url_for("tasks.index"),
    )


@tasks_bp.route("/lookup-issue", methods=["GET"])
@login_required
def lookup_issue():
    raw_issue_id = (request.args.get("redmine_issue_id") or "").strip()
    if not raw_issue_id.isdigit():
        return jsonify(
            {
                "ok": False,
                "error_code": "unknown",
                "message": "не удалось получить задачу",
            }
        )
    issue_id = int(raw_issue_id)
    result = lookup_redmine_issue(current_user, issue_id)
    return jsonify(result.to_dict())


@tasks_bp.route("/", methods=["POST"])
@login_required
def create():
    form = TaskForm()
    _populate_activity_choices(form)
    if not form.validate_on_submit():
        hours, hours_error = parse_hours(form.hours.data or "")
        return _render_task_form(
            form,
            form_action=url_for("tasks.create"),
            cancel_url=url_for("tasks.index"),
            hours_validation=hours_error,
            status_code=422,
        )

    try:
        issue_id = int(form.redmine_issue_id.data.strip())
    except (TypeError, ValueError):
        return _render_task_form(
            form,
            form_action=url_for("tasks.create"),
            cancel_url=url_for("tasks.index"),
            redmine_error="не удалось получить задачу",
            status_code=422,
        )

    issue_result = lookup_redmine_issue(current_user, issue_id)
    if not issue_result.ok:
        return _render_task_form(
            form,
            form_action=url_for("tasks.create"),
            cancel_url=url_for("tasks.index"),
            redmine_error=issue_result.message or "не удалось получить задачу",
            status_code=422,
        )

    hours, hours_error = parse_hours(form.hours.data)
    if hours_error:
        return _render_task_form(
            form,
            form_action=url_for("tasks.create"),
            cancel_url=url_for("tasks.index"),
            hours_validation=hours_error,
            status_code=422,
        )

    activity = db.session.get(Activity, form.activity_id.data)
    if activity is None or not activity.is_active:
        return _render_task_form(
            form,
            form_action=url_for("tasks.create"),
            cancel_url=url_for("tasks.index"),
            status_code=422,
        )

    task = Task(
        user_id=current_user.id,
        redmine_issue_id=issue_id,
        redmine_issue_title=issue_result.title or "",
        activity_id=activity.id,
        hours=hours,
        comment=(form.comment.data or "").strip() or None,
    )
    db.session.add(task)
    db.session.commit()
    return redirect(url_for("tasks.detail", task_id=task.id))


@tasks_bp.route("/<int:task_id>", methods=["GET"])
@login_required
def detail(task_id: int):
    task = _get_owned_task(task_id)
    form = TaskForm(obj=task)
    form.redmine_issue_id.data = str(task.redmine_issue_id)
    form.redmine_issue_title.data = task.redmine_issue_title
    form.hours.data = task.hours_display
    form.comment.data = task.comment or ""
    _populate_activity_choices(form)
    form.activity_id.data = task.activity_id
    alias_form = TaskAliasForm()
    return render_template(
        "tasks/detail.html",
        task=task,
        form=form,
        alias_form=alias_form,
    )


@tasks_bp.route("/<int:task_id>/edit", methods=["POST"])
@login_required
def edit(task_id: int):
    task = _get_owned_task(task_id)
    form = TaskForm()
    _populate_activity_choices(form)
    if not form.validate_on_submit():
        alias_form = TaskAliasForm()
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
                hours_validation="must_be_greater_than_zero",
            ),
            422,
        )

    try:
        issue_id = int(form.redmine_issue_id.data.strip())
    except (TypeError, ValueError):
        alias_form = TaskAliasForm()
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
                redmine_error="не удалось получить задачу",
            ),
            422,
        )

    issue_result = lookup_redmine_issue(current_user, issue_id)
    if not issue_result.ok:
        alias_form = TaskAliasForm()
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
                redmine_error=issue_result.message or "не удалось получить задачу",
            ),
            422,
        )

    hours, hours_error = parse_hours(form.hours.data)
    if hours_error:
        alias_form = TaskAliasForm()
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
                hours_validation=hours_error,
            ),
            422,
        )

    activity = db.session.get(Activity, form.activity_id.data)
    if activity is None or not activity.is_active:
        alias_form = TaskAliasForm()
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
            ),
            422,
        )

    task.redmine_issue_id = issue_id
    task.redmine_issue_title = issue_result.title or ""
    task.activity_id = activity.id
    task.hours = hours
    task.comment = (form.comment.data or "").strip() or None
    db.session.commit()
    return render_template(
        "tasks/detail.html",
        task=task,
        form=form,
        alias_form=TaskAliasForm(),
    )


@tasks_bp.route("/<int:task_id>/archive", methods=["POST"])
@login_required
def archive(task_id: int):
    task = _get_owned_task(task_id)
    task.is_archived = True
    db.session.commit()
    form = TaskForm(obj=task)
    form.redmine_issue_id.data = str(task.redmine_issue_id)
    form.redmine_issue_title.data = task.redmine_issue_title
    form.hours.data = task.hours_display
    form.comment.data = task.comment or ""
    _populate_activity_choices(form)
    form.activity_id.data = task.activity_id
    return render_template(
        "tasks/detail.html",
        task=task,
        form=form,
        alias_form=TaskAliasForm(),
    )


@tasks_bp.route("/<int:task_id>/delete", methods=["POST"])
@login_required
def delete(task_id: int):
    task = _get_owned_task(task_id)
    db.session.delete(task)
    db.session.commit()
    tasks = (
        Task.query.filter_by(user_id=current_user.id)
        .order_by(Task.created_at.desc())
        .all()
    )
    return render_template("tasks/index.html", tasks=tasks)


@tasks_bp.route("/<int:task_id>/aliases", methods=["POST"])
@login_required
def add_alias(task_id: int):
    task = _get_owned_task(task_id)
    alias_form = TaskAliasForm()
    form = TaskForm()
    _populate_activity_choices(form)
    form.redmine_issue_id.data = str(task.redmine_issue_id)
    form.redmine_issue_title.data = task.redmine_issue_title
    form.hours.data = task.hours_display
    form.comment.data = task.comment or ""
    form.activity_id.data = task.activity_id

    if not alias_form.validate_on_submit():
        return (
            render_template(
                "tasks/detail.html",
                task=task,
                form=form,
                alias_form=alias_form,
            ),
            422,
        )

    alias_value = (alias_form.alias.data or "").strip()
    existing = TaskAlias.query.filter_by(task_id=task.id, alias=alias_value).first()
    if existing is None:
        db.session.add(TaskAlias(task_id=task.id, alias=alias_value))
        db.session.commit()
    return render_template(
        "tasks/detail.html",
        task=task,
        form=form,
        alias_form=TaskAliasForm(),
    )


@tasks_bp.route("/<int:task_id>/aliases/<int:alias_id>/delete", methods=["POST"])
@login_required
def delete_alias(task_id: int, alias_id: int):
    task = _get_owned_task(task_id)
    alias = db.session.get(TaskAlias, alias_id)
    if alias is None or alias.task_id != task.id:
        abort(404)

    db.session.delete(alias)
    db.session.commit()

    form = TaskForm()
    _populate_activity_choices(form)
    form.redmine_issue_id.data = str(task.redmine_issue_id)
    form.redmine_issue_title.data = task.redmine_issue_title
    form.hours.data = task.hours_display
    form.comment.data = task.comment or ""
    form.activity_id.data = task.activity_id
    return render_template(
        "tasks/detail.html",
        task=task,
        form=form,
        alias_form=TaskAliasForm(),
    )
