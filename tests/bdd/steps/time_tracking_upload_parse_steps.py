from pytest_bdd import given, parsers, then, when

from app.models import TimeTrackingProcess, User

from tests.bdd.bdd_utils import clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext
from tests.bdd.excel_helpers import build_non_xlsx_bytes, build_xlsx_bytes


@given(
    parsers.re(
        r'в системе существует Excel файл "(?P<file_name>[^"]+)" со структурой:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def excel_file_with_structure(file_name: str, table: str, api_client: AppDriver) -> None:
    rows = inline_table_to_dicts(table)
    content = build_xlsx_bytes(rows)
    api_client.store_upload_file(clean(file_name), content)


@given(parsers.parse('в системе существует файл "{file_name}" для загрузки трудозатрат'))
def upload_file_for_time_tracking(file_name: str, api_client: AppDriver) -> None:
    normalized_file_name = clean(file_name)
    extension = normalized_file_name.rsplit(".", 1)[-1].lower()
    if extension == "xlsx":
        content = build_xlsx_bytes(
            [
                {
                    "Название": "Задача",
                    "Дата": "2026-08-10",
                    "Длительность": "1.5",
                }
            ]
        )
    else:
        content = build_non_xlsx_bytes(normalized_file_name)
    api_client.store_upload_file(normalized_file_name, content)


@when(
    parsers.parse(
        'пользователь "{login}" загружает файл "{file_name}" на страницу трекинга времени'
    )
)
def upload_time_tracking_file(api_client: AppDriver, login: str, file_name: str) -> None:
    api_client.upload_time_tracking_file(clean(login), clean(file_name))


@then(parsers.parse('система перенаправляет пользователя "{login}" на страницу "{page_name}"'))
def redirected_to_time_tracking_page(test_context: BddContext, login: str, page_name: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ."
    assert response.status_code in {301, 302, 303, 307, 308}, (
        f"Ожидался redirect, получен статус {response.status_code}."
    )
    location = test_context.redirect_location
    if clean(page_name) == "Мапинга данных":
        assert (
            "/time-tracking/mapping" in location
            or (
                "/time-tracking/processes/" in location
                and location.rstrip("/").endswith("/mapping")
            )
        ), f"Ожидался redirect на страницу мапинга, получено '{location}'."
        return
    raise AssertionError(f"Неизвестная страница '{page_name}'.")


@then(
    parsers.parse(
        'система сохраняет "{accepted_rows}" валидных строк для страницы "{page_name}"'
    )
)
def accepted_rows_saved_for_mapping_page(
    api_client: AppDriver,
    accepted_rows: str,
    page_name: str,
) -> None:
    assert clean(page_name) == "Мапинга данных", f"Неизвестная страница '{page_name}'."
    login = api_client.context.auth_login
    assert login is not None, "Ожидался аутентифицированный пользователь."
    user = User.query.filter_by(login=login).first()
    assert user is not None, f"Пользователь '{login}' не найден."
    expected_count = int(clean(accepted_rows))

    process = (
        TimeTrackingProcess.query.filter_by(user_id=user.id)
        .order_by(TimeTrackingProcess.id.desc())
        .first()
    )
    if process is not None:
        assert len(process.rows) == expected_count, (
            f"Ожидалось {expected_count} валидных строк процесса, получено {len(process.rows)}."
        )
        return

    with api_client.client.session_transaction() as session:
        all_imports = session.get(AppDriver.TIME_TRACKING_IMPORT_SESSION_KEY, {})
        user_import = all_imports.get(str(user.id), {})
        rows = user_import.get("rows", [])
    assert len(rows) == expected_count, (
        f"Ожидалось {expected_count} валидных строк, получено {len(rows)}."
    )


@then("система пишет в серверный лог причину пропуска каждой невалидной строки")
def skip_reasons_logged(caplog) -> None:
    skip_logs = [
        record
        for record in caplog.records
        if "пропуск" in record.getMessage().lower()
        or "skip" in record.getMessage().lower()
        or "невалид" in record.getMessage().lower()
    ]
    assert skip_logs, "Ожидались записи в серверном логе о пропуске невалидных строк."
