from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateColumn

from app.extensions import db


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
