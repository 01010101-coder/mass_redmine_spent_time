from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from app.extensions import db
from app.models import Task


def _compile_add_column_sql(table_name: str, column) -> str:
    column_definition = str(
        CreateColumn(column).compile(dialect=db.engine.dialect)
    ).strip()
    return f"ALTER TABLE {table_name} ADD COLUMN {column_definition}"


def upgrade_schema() -> None:
    # AICODE-NOTE: MVP без Alembic — недостающие колонки берём из ORM-метаданных, не из списка в тесте.
    inspector = inspect(db.engine)
    existing_tables = set(inspector.get_table_names())
    pending_changes = False

    for table_name, table in db.metadata.tables.items():
        if table_name not in existing_tables:
            continue

        existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
        model_columns = {column.name for column in table.columns}
        missing_columns = model_columns - existing_columns

        for column_name in sorted(missing_columns):
            column = table.columns[column_name]
            db.session.execute(text(_compile_add_column_sql(table_name, column)))
            pending_changes = True

    if pending_changes:
        db.session.commit()

    _backfill_task_titles()


def _backfill_task_titles() -> None:
    # AICODE-NOTE: После добавления tasks.title заполняем его из redmine_issue_title с детерминированным суффиксом при дублях.
    inspector = inspect(db.engine)
    if "tasks" not in inspector.get_table_names():
        return
    existing_columns = {column["name"] for column in inspector.get_columns("tasks")}
    if "title" not in existing_columns:
        return

    tasks = Task.query.order_by(Task.user_id.asc(), Task.id.asc()).all()
    if not tasks:
        return

    titles_by_user: dict[int, set[str]] = {}
    changed = False
    for task in tasks:
        current_title = (task.title or "").strip()
        if current_title:
            titles_by_user.setdefault(task.user_id, set()).add(current_title)
            continue

        base_title = (task.redmine_issue_title or "").strip() or f"Задача {task.id}"
        candidate = base_title
        user_titles = titles_by_user.setdefault(task.user_id, set())
        if candidate in user_titles:
            candidate = f"{base_title} ({task.id})"
        while candidate in user_titles:
            candidate = f"{base_title} ({task.id})"
        task.title = candidate
        user_titles.add(candidate)
        changed = True

    if changed:
        db.session.commit()
