from functools import wraps

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models import TimeTrackingProcess, TimeTrackingProcessRow
from app.time_tracking.process_services import (
    assign_row_task,
    cancel_process,
    create_process_from_rows,
    post_process_to_redmine,
    process_counters,
    rematch_process_rows,
    rollback_process_from_redmine,
    search_user_tasks,
)
from app.time_tracking.services import ParseError, parse_time_tracking_xlsx
from app.time_tracking.session_store import get_user_rows, set_user_import

time_tracking_bp = Blueprint("time_tracking", __name__, url_prefix="/time-tracking")

XLSX_ONLY_MESSAGE = "Поддерживается только формат .xlsx"


def login_required_redirect(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("auth.login", next=request.url))
        return view(*args, **kwargs)

    return wrapped


def _is_xlsx_upload(file) -> bool:
    if file is None or not file.filename:
        return False
    return file.filename.lower().endswith(".xlsx")


def _get_owned_process(process_id: int) -> TimeTrackingProcess:
    process = db.session.get(TimeTrackingProcess, process_id)
    if process is None or process.user_id != current_user.id:
        abort(404)
    return process


def _get_owned_row(process: TimeTrackingProcess, row_id: int) -> TimeTrackingProcessRow:
    row = db.session.get(TimeTrackingProcessRow, row_id)
    if row is None or row.process_id != process.id:
        abort(404)
    return row


@time_tracking_bp.route("/upload", methods=["GET"])
@login_required_redirect
def upload():
    return render_template("time_tracking/upload.html")


@time_tracking_bp.route("/upload", methods=["POST"])
@login_required_redirect
def upload_post():
    file = request.files.get("file")

    if not _is_xlsx_upload(file):
        return render_template(
            "time_tracking/upload.html",
            error_message=XLSX_ONLY_MESSAGE,
        ), 422

    file_bytes = file.read()
    try:
        result = parse_time_tracking_xlsx(file_bytes)
    except ParseError as error:
        return render_template(
            "time_tracking/upload.html",
            error_message=error.message,
        ), 422

    # AICODE-NOTE: Этап 2 хранит импорт как постоянный процесс; сессия остаётся для stage1-совместимости.
    set_user_import(current_user.id, result.rows, result.skipped_count)
    process = create_process_from_rows(
        user_id=current_user.id,
        rows=result.rows,
        source_filename=file.filename,
    )

    if result.skipped_count > 0:
        flash(f"Пропущено {result.skipped_count} строк", "success")
    else:
        flash("Файл успешно загружен", "success")

    return redirect(url_for("time_tracking.process_mapping", process_id=process.id))


@time_tracking_bp.route("/mapping", methods=["GET"])
@login_required_redirect
def mapping():
    # AICODE-NOTE: Без process_id страница остаётся обзорной (stage1) без сопоставления задач.
    rows = get_user_rows(current_user.id)
    return render_template(
        "time_tracking/mapping.html",
        rows=rows,
        process=None,
        read_only=True,
        show_task_mapping=False,
        counters=None,
    )


@time_tracking_bp.route("/processes/<int:process_id>/mapping", methods=["GET"])
@login_required_redirect
def process_mapping(process_id: int):
    process = _get_owned_process(process_id)
    counters = process_counters(process)
    return render_template(
        "time_tracking/mapping.html",
        rows=process.rows,
        process=process,
        read_only=process.is_read_only,
        show_task_mapping=True,
        counters=counters,
    )


@time_tracking_bp.route("/processes/<int:process_id>/rows/<int:row_id>/task", methods=["POST"])
@login_required_redirect
def assign_task(process_id: int, row_id: int):
    process = _get_owned_process(process_id)
    row = _get_owned_row(process, row_id)
    if process.is_read_only:
        return jsonify({"ok": False, "message": "Процесс доступен только для чтения."}), 422

    payload = request.get_json(silent=True) or {}
    raw_task_id = payload.get("task_id")
    task_id = int(raw_task_id) if raw_task_id not in (None, "") else None
    try:
        assign_row_task(process=process, row=row, task_id=task_id)
    except ValueError as error:
        return jsonify({"ok": False, "message": str(error)}), 422

    task_title = row.task.redmine_issue_title if row.task else None
    return jsonify(
        {
            "ok": True,
            "task_id": row.task_id,
            "task_title": task_title,
            "task_url": url_for("tasks.detail", task_id=row.task_id) if row.task_id else None,
            "match_source": row.match_source,
        }
    )


@time_tracking_bp.route("/processes/<int:process_id>/rematch", methods=["POST"])
@login_required_redirect
def rematch(process_id: int):
    process = _get_owned_process(process_id)
    try:
        rematch_process_rows(process)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("time_tracking.process_mapping", process_id=process.id))

    flash("Сопоставление задач обновлено", "success")
    return redirect(url_for("time_tracking.process_mapping", process_id=process.id))


@time_tracking_bp.route("/processes/<int:process_id>/cancel", methods=["POST"])
@login_required_redirect
def cancel(process_id: int):
    process = _get_owned_process(process_id)
    try:
        cancel_process(process)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("time_tracking.process_mapping", process_id=process.id))

    flash("Процесс отменён", "success")
    return redirect(url_for("time_tracking.process_mapping", process_id=process.id))


@time_tracking_bp.route("/processes/<int:process_id>/post", methods=["POST"])
@login_required_redirect
def post(process_id: int):
    process = _get_owned_process(process_id)
    try:
        result = post_process_to_redmine(process, current_user)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("time_tracking.process_mapping", process_id=process.id))

    if result["ok"]:
        flash(result["message"], "success")
    else:
        flash(result["message"], "error")
    return redirect(url_for("time_tracking.process_mapping", process_id=process.id))


@time_tracking_bp.route("/processes/<int:process_id>/rollback", methods=["POST"])
@login_required_redirect
def rollback(process_id: int):
    process = _get_owned_process(process_id)
    try:
        result = rollback_process_from_redmine(process, current_user)
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("time_tracking.process_mapping", process_id=process.id))

    if result["ok"]:
        flash(result["message"], "success")
    else:
        flash(result["message"], "error")
    return redirect(url_for("time_tracking.process_mapping", process_id=process.id))


@time_tracking_bp.route("/tasks/search", methods=["GET"])
@login_required_redirect
def tasks_search():
    query = request.args.get("q", "")
    results = search_user_tasks(current_user.id, query)
    return jsonify({"ok": True, "results": results})
