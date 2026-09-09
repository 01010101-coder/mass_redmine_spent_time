import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from app.extensions import db
from app.models import Task, TaskAlias, TimeTrackingProcess, TimeTrackingProcessRow
from app.redmine.connection_status import mark_redmine_connection_success
from app.redmine.client import create_time_entry, delete_time_entry


def normalize_alias_text(value: str) -> str:
    text = (value or "").strip().lower()
    return re.sub(r"\s+", " ", text)


def _task_sort_key(task: Task) -> tuple:
    return (
        -(task.updated_at.timestamp() if task.updated_at else 0),
        -task.id,
    )


def find_matching_task(user_id: int, source_name: str) -> tuple[Task | None, str]:
    # AICODE-NOTE: Автосопоставление сначала использует alias, затем title; при конфликте — самая новая задача.
    normalized = normalize_alias_text(source_name)
    if not normalized:
        return None, TimeTrackingProcessRow.MATCH_NONE

    alias_tasks: list[Task] = []
    aliases = (
        TaskAlias.query.join(Task)
        .filter(Task.user_id == user_id, Task.is_archived.is_(False))
        .all()
    )
    for alias in aliases:
        if normalize_alias_text(alias.alias) == normalized:
            alias_tasks.append(alias.task)

    if alias_tasks:
        best = sorted(alias_tasks, key=_task_sort_key)[0]
        return best, TimeTrackingProcessRow.MATCH_AUTO_ALIAS

    title_tasks: list[Task] = []
    for task in Task.query.filter_by(user_id=user_id, is_archived=False).all():
        if normalize_alias_text(task.redmine_issue_title) == normalized:
            title_tasks.append(task)

    if title_tasks:
        best = sorted(title_tasks, key=_task_sort_key)[0]
        return best, TimeTrackingProcessRow.MATCH_AUTO_TITLE

    return None, TimeTrackingProcessRow.MATCH_NONE


def create_process_from_rows(
    *,
    user_id: int,
    rows: list[dict],
    source_filename: str | None = None,
) -> TimeTrackingProcess:
    process = TimeTrackingProcess(
        user_id=user_id,
        status=TimeTrackingProcess.STATUS_IN_PROGRESS,
        source_filename=source_filename,
        started_at=datetime.utcnow(),
    )
    db.session.add(process)
    db.session.flush()

    for row in rows:
        task, match_source = find_matching_task(user_id, row["name"])
        process_row = TimeTrackingProcessRow(
            process_id=process.id,
            row_number=int(row["row_number"]),
            name=row["name"],
            work_date=row["work_date"],
            duration=str(row["duration"]),
            task_id=task.id if task else None,
            match_source=match_source,
        )
        db.session.add(process_row)

    db.session.commit()
    return process


def search_user_tasks(user_id: int, query: str) -> list[dict]:
    normalized_query = normalize_alias_text(query)
    tasks = Task.query.filter_by(user_id=user_id, is_archived=False).all()
    results: list[dict] = []

    for task in tasks:
        title_norm = normalize_alias_text(task.redmine_issue_title)
        issue_text = str(task.redmine_issue_id)
        alias_norms = [normalize_alias_text(alias.alias) for alias in task.aliases]
        if not normalized_query or (
            normalized_query in title_norm
            or normalized_query in issue_text
            or any(normalized_query in alias_norm for alias_norm in alias_norms)
        ):
            results.append(
                {
                    "id": task.id,
                    "redmine_issue_id": task.redmine_issue_id,
                    "title": task.redmine_issue_title,
                    "label": f"{task.redmine_issue_id} | {task.redmine_issue_title}",
                }
            )

    results.sort(key=lambda item: (item["redmine_issue_id"], item["title"].lower()))
    return results


def list_user_processes(user_id: int) -> list[TimeTrackingProcess]:
    processes = TimeTrackingProcess.query.filter_by(user_id=user_id).all()
    return sorted(
        processes,
        key=lambda process: (
            TimeTrackingProcess.STATUS_SORT_ORDER.get(process.status, 99),
            process.started_at or datetime.min,
            process.id,
        ),
    )


def assign_row_task(
    *,
    process: TimeTrackingProcess,
    row: TimeTrackingProcessRow,
    task_id: int | None,
) -> None:
    if process.is_read_only:
        raise ValueError("Процесс доступен только для чтения.")
    if task_id is None:
        row.task_id = None
        row.match_source = TimeTrackingProcessRow.MATCH_NONE
    else:
        task = db.session.get(Task, task_id)
        if task is None or task.user_id != process.user_id:
            raise ValueError("Задача не найдена.")
        row.task_id = task.id
        row.match_source = TimeTrackingProcessRow.MATCH_MANUAL
    db.session.commit()


def rematch_process_rows(process: TimeTrackingProcess) -> int:
    # AICODE-NOTE: Кнопка «Определить» заново прогоняет автомаппинг для неотправленных строк.
    if process.is_read_only:
        raise ValueError("Процесс доступен только для чтения.")

    updated = 0
    for row in process.rows:
        if row.posted_to_redmine:
            continue
        task, match_source = find_matching_task(process.user_id, row.name)
        new_task_id = task.id if task else None
        if row.task_id != new_task_id or row.match_source != match_source:
            updated += 1
        row.task_id = new_task_id
        row.match_source = match_source
    db.session.commit()
    return updated


def cancel_process(process: TimeTrackingProcess) -> None:
    if not process.can_cancel:
        raise ValueError("Процесс нельзя отменить.")
    process.status = TimeTrackingProcess.STATUS_CANCELLED
    process.finished_at = datetime.utcnow()
    process.error_message = None
    db.session.commit()


def _parse_hours(duration: str) -> Decimal:
    text = str(duration).strip().replace(",", ".")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Некорректная длительность") from exc
    if value <= 0:
        raise ValueError("Длительность должна быть больше нуля")
    return value


def post_process_to_redmine(process: TimeTrackingProcess, user) -> dict:
    if not process.can_post:
        raise ValueError("Отправка недоступна для текущего статуса процесса.")

    api_key = user.get_redmine_api_key()
    base_url = user.redmine_base_url
    if not api_key or not base_url:
        raise ValueError("В профиле не заполнены Redmine API ключ или Base URL.")

    process.status = TimeTrackingProcess.STATUS_POSTING
    process.error_message = None
    db.session.commit()

    rows_to_post = [
        row
        for row in process.rows
        if row.task_id is not None and not row.posted_to_redmine
    ]

    sent_count = 0
    has_error = False

    for row in rows_to_post:
        task = row.task
        if task is None:
            continue
        activity = task.activity
        hours = _parse_hours(row.duration)
        result = create_time_entry(
            api_key=api_key,
            base_url=base_url,
            issue_id=task.redmine_issue_id,
            hours=float(hours),
            spent_on=row.work_date,
            activity_id=activity.redmine_id if activity else None,
            comments=task.comment,
        )
        sent_count += 1
        if result.ok:
            row.posted_to_redmine = True
            row.redmine_time_entry_id = result.time_entry_id
            row.post_error = None
        else:
            has_error = True
            row.post_error = result.message or result.error_code or "ошибка отправки"
            db.session.commit()
            break

    if has_error:
        process.status = TimeTrackingProcess.STATUS_FAILED
        process.error_message = "Не удалось отправить все трудозатраты"
        process.finished_at = None
        db.session.commit()
        return {
            "ok": False,
            "sent_count": sent_count,
            "message": process.error_message,
        }

    process.status = TimeTrackingProcess.STATUS_COMPLETED
    process.error_message = None
    process.finished_at = datetime.utcnow()
    mark_redmine_connection_success(user)
    db.session.commit()
    return {
        "ok": True,
        "sent_count": sent_count,
        "message": "Трудозатраты успешно отправлены",
    }


def rollback_process_from_redmine(process: TimeTrackingProcess, user) -> dict:
    if not process.can_rollback:
        raise ValueError("Откат недоступен: нет отправленных трудозатрат.")

    api_key = user.get_redmine_api_key()
    base_url = user.redmine_base_url
    if not api_key or not base_url:
        raise ValueError("В профиле не заполнены Redmine API ключ или Base URL.")

    rows_to_rollback = [
        row
        for row in process.rows
        if row.posted_to_redmine and row.redmine_time_entry_id is not None
    ]
    if not rows_to_rollback:
        raise ValueError("Откат недоступен: нет сохранённых id трудозатрат.")

    deleted_count = 0
    for row in rows_to_rollback:
        result = delete_time_entry(
            api_key=api_key,
            base_url=base_url,
            time_entry_id=row.redmine_time_entry_id,
        )
        if not result.ok:
            process.status = TimeTrackingProcess.STATUS_FAILED
            process.error_message = (
                result.message or result.error_code or "Не удалось откатить трудозатраты"
            )
            process.finished_at = None
            db.session.commit()
            return {
                "ok": False,
                "deleted_count": deleted_count,
                "message": process.error_message,
            }

        row.posted_to_redmine = False
        row.redmine_time_entry_id = None
        row.post_error = None
        deleted_count += 1
        db.session.commit()

    process.status = TimeTrackingProcess.STATUS_IN_PROGRESS
    process.error_message = None
    process.finished_at = None
    mark_redmine_connection_success(user)
    db.session.commit()
    return {
        "ok": True,
        "deleted_count": deleted_count,
        "message": "Отправленные трудозатраты откатены",
    }


def process_counters(process: TimeTrackingProcess) -> dict:
    total = len(process.rows)
    mapped = sum(1 for row in process.rows if row.task_id is not None)
    posted = sum(1 for row in process.rows if row.posted_to_redmine)
    return {
        "total": total,
        "mapped": mapped,
        "unmapped": total - mapped,
        "posted": posted,
    }
