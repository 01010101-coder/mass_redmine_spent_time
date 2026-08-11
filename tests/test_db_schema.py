import pytest
from sqlalchemy import inspect, text

from app.db_upgrade import upgrade_schema
from app.extensions import db
from app.models import User


def _model_column_names(table) -> set[str]:
    return {column.name for column in table.columns}


def _db_column_names(table_name: str) -> set[str]:
    inspector = inspect(db.engine)
    return {column["name"] for column in inspector.get_columns(table_name)}


def _missing_model_columns_in_db(table_name: str, table) -> set[str]:
    return _model_column_names(table) - _db_column_names(table_name)


def _assert_all_tables_match_models() -> None:
    inspector = inspect(db.engine)
    db_tables = set(inspector.get_table_names())

    for table_name, table in db.metadata.tables.items():
        assert table_name in db_tables, (
            f"Таблица '{table_name}' из ORM-модели отсутствует в SQLite."
        )

        missing_in_db = _missing_model_columns_in_db(table_name, table)
        assert not missing_in_db, (
            f"Таблица '{table_name}': в SQLite не хватает колонок из модели: "
            f"{sorted(missing_in_db)}"
        )


def test_db_columns_match_models_for_all_tables(app) -> None:
    with app.app_context():
        _assert_all_tables_match_models()


def test_upgrade_schema_restores_missing_columns_for_all_tables(app) -> None:
    with app.app_context():
        for table_name, table in db.metadata.tables.items():
            droppable_columns = [
                column for column in table.columns if not column.primary_key
            ]
            if not droppable_columns:
                continue

            column_to_drop = droppable_columns[-1]
            db.session.execute(
                text(f"ALTER TABLE {table_name} DROP COLUMN {column_to_drop.name}")
            )
            db.session.commit()

            missing_before_upgrade = _missing_model_columns_in_db(table_name, table)
            assert column_to_drop.name in missing_before_upgrade, (
                f"Ожидалось, что колонка '{column_to_drop.name}' будет удалена "
                f"из таблицы '{table_name}'."
            )

            upgrade_schema()

            missing_after_upgrade = _missing_model_columns_in_db(table_name, table)
            assert not missing_after_upgrade, (
                f"После upgrade_schema в таблице '{table_name}' не хватает колонок: "
                f"{sorted(missing_after_upgrade)}"
            )

            _assert_all_tables_match_models()
