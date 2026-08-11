from pytest_bdd import given, parsers, then, when

from tests.bdd.bdd_utils import clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


@given(
    parsers.re(
        r'у пользователя "(?P<login>[^"]+)" в текущем импорте есть строки:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_import_rows(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.store_import_rows(clean(login), rows)


@given(
    parsers.re(
        r'у пользователя "(?P<login>[^"]+)" существует процесс импорта:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_has_import_process(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Ожидалась одна строка процесса."
    row = rows[0]
    api_client.create_time_tracking_process(
        login=clean(login),
        process_id=clean(row["process_id"]),
        status=clean(row["status"]),
        started_at=clean(row["started_at"]),
    )


@given(
    parsers.parse(
        'у процесса "{process_id}" есть URL мапинга "{mapping_url}"'
    )
)
def process_has_mapping_url(
    api_client: AppDriver,
    process_id: str,
    mapping_url: str,
) -> None:
    expected = clean(mapping_url)
    assert expected == f"/time-tracking/processes/{clean(process_id)}/mapping"
    api_client.context.last_process_mapping_url = expected


@given(
    parsers.parse(
        'пользователь "{login}" перешел со страницы мапинга процесса "{process_id}" на страницу "{path}"'
    )
)
def user_left_mapping_to_path(
    api_client: AppDriver,
    login: str,
    process_id: str,
    path: str,
) -> None:
    api_client.open_process_mapping_page(clean(login), clean(process_id))
    api_client.open_path(clean(login), clean(path))


@when(parsers.parse('пользователь "{login}" открывает страницу "Мапинга данных"'))
def open_mapping_page(api_client: AppDriver, login: str) -> None:
    api_client.open_time_tracking_mapping_page(clean(login))


@when(
    parsers.parse(
        'пользователь "{login}" выполняет возврат в браузере на предыдущую страницу'
    )
)
def browser_back(api_client: AppDriver, login: str) -> None:
    api_client.browser_back_to_process_mapping(clean(login))


@then(parsers.parse('система показывает колонку "{column_name}" на странице "Мапинга данных"'))
def mapping_column_visible(test_context: BddContext, column_name: str) -> None:
    expected = clean(column_name)
    assert f'data-column="{expected}"' in test_context.message, (
        f"Ожидалась колонка '{expected}' на странице мапинга."
    )


@then(parsers.parse('система показывает строку "{row_number}" с названием "{name}"'))
def mapping_row_visible(test_context: BddContext, row_number: str, name: str) -> None:
    expected_row_number = clean(row_number)
    expected_name = clean(name)
    assert f'data-row-number="{expected_row_number}"' in test_context.message, (
        f"Ожидалась строка с номером '{expected_row_number}'."
    )
    assert f'data-row-name="{expected_name}"' in test_context.message, (
        f"Ожидалось название '{expected_name}' в строке '{expected_row_number}'."
    )


@then(
    parsers.parse(
        'система показывает запись "{name}" на странице "Мапинга данных"'
    )
)
def mapping_record_visible(test_context: BddContext, name: str) -> None:
    expected = clean(name)
    assert f'data-row-name="{expected}"' in test_context.message, (
        f"Ожидалась запись '{expected}' на странице мапинга."
    )


@then(
    parsers.parse(
        'система не показывает запись "{name}" на странице "Мапинга данных"'
    )
)
def mapping_record_not_visible(test_context: BddContext, name: str) -> None:
    expected = clean(name)
    assert f'data-row-name="{expected}"' not in test_context.message, (
        f"Запись '{expected}' не должна отображаться на странице мапинга."
    )


@then(
    parsers.parse(
        'система показывает в строке "{ui_position}" значение номера "{expected_number}"'
    )
)
def mapping_row_number_value(
    test_context: BddContext,
    ui_position: str,
    expected_number: str,
) -> None:
    expected_position = clean(ui_position)
    expected_value = clean(expected_number)
    assert f'data-row-position="{expected_position}"' in test_context.message, (
        f"Ожидалась строка с позицией '{expected_position}'."
    )
    position_index = test_context.message.find(f'data-row-position="{expected_position}"')
    assert position_index != -1, f"Строка с позицией '{expected_position}' не найдена."
    snippet_start = test_context.message[max(0, position_index - 200): position_index + 200]
    assert f'data-row-number="{expected_value}"' in snippet_start, (
        f"Ожидался номер '{expected_value}' в строке '{expected_position}'."
    )


@then(
    parsers.parse(
        'система не показывает элементы выбора задачи Redmine на странице "Мапинга данных"'
    )
)
def mapping_redmine_select_not_visible(test_context: BddContext) -> None:
    assert "data-redmine-issue-select" not in test_context.message, (
        "Элементы выбора задачи Redmine не должны отображаться на странице мапинга."
    )


@then(
    parsers.parse(
        'система не показывает элементы поиска задачи Redmine на странице "Мапинга данных"'
    )
)
def mapping_redmine_search_not_visible(test_context: BddContext) -> None:
    assert "data-redmine-issue-search" not in test_context.message, (
        "Элементы поиска задачи Redmine не должны отображаться на странице мапинга."
    )


@then(
    parsers.parse(
        'система не показывает действия сопоставления с Redmine на странице "Мапинга данных"'
    )
)
def mapping_redmine_actions_not_visible(test_context: BddContext) -> None:
    assert "data-redmine-mapping-action" not in test_context.message, (
        "Действия сопоставления с Redmine не должны отображаться на странице мапинга."
    )


@then(parsers.parse('система открывает страницу "{path}"'))
def system_opens_path(test_context: BddContext, path: str) -> None:
    expected = clean(path)
    if test_context.response is not None and test_context.response.status_code == 200:
        process_id = expected.rstrip("/").split("/")[-2]
        assert f'data-process-id="{process_id}"' in test_context.message, (
            f"Ожидалась страница процесса '{expected}'."
        )
        return
    assert expected in (test_context.redirect_location or ""), (
        f"Ожидался путь '{expected}', получено '{test_context.redirect_location}'."
    )


@then(parsers.parse('система показывает данные процесса "{process_id}"'))
def system_shows_process_data(test_context: BddContext, process_id: str) -> None:
    expected = clean(process_id)
    assert f'data-process-id="{expected}"' in test_context.message, (
        f"Ожидались данные процесса '{expected}' на странице мапинга."
    )
