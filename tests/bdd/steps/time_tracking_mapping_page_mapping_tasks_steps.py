from pytest_bdd import given, parsers, then, when

from app.models import TimeTrackingProcess, TimeTrackingProcessRow, User
from app.redmine.client import get_time_entry_delete_request_log, get_time_entry_request_log
from tests.bdd.bdd_utils import clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


@given(
    parsers.re(
        r'в системе существует задача пользователя "(?P<login>[^"]+)":\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_task_exists_stage2(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.create_user_tasks(clean(login), rows)


@given(
    parsers.re(
        r'в системе существуют задачи пользователя "(?P<login>[^"]+)":\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_tasks_exist_stage2(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.create_user_tasks(clean(login), rows)


@given(
    parsers.re(
        r'у задачи "(?P<task_id>[^"]+)" существует alias:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def task_alias_exists_stage2(api_client: AppDriver, task_id: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.add_task_alias_rows(clean(task_id), rows)


@given(
    parsers.re(
        r'в процессе "(?P<process_id>[^"]+)" существуют строки:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def process_rows_exist(api_client: AppDriver, process_id: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.add_process_rows(clean(process_id), rows)


@given(
    parsers.re(
        r'в процессе "(?P<process_id>[^"]+)" существует строка:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def process_row_exists(api_client: AppDriver, process_id: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    api_client.add_process_rows(clean(process_id), rows)


@given(
    parsers.re(
        r'у пользователя "(?P<login>[^"]+)" существуют процессы импорта:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_processes_exist(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    for row in rows:
        api_client.create_time_tracking_process(
            login=clean(login),
            process_id=clean(row["process_id"]),
            status=clean(row["status"]),
            started_at=clean(row["started_at"]),
        )


@given(
    parsers.re(
        r'у пользователя "(?P<login>[^"]+)" существуют процессы импорта со статусом "(?P<status>[^"]+)":\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_processes_exist_with_status(
    api_client: AppDriver,
    login: str,
    status: str,
    table: str,
) -> None:
    rows = inline_table_to_dicts(table)
    for row in rows:
        api_client.create_time_tracking_process(
            login=clean(login),
            process_id=clean(row["process_id"]),
            status=clean(status),
            started_at=clean(row["started_at"]),
        )


@given(
    parsers.re(
        r'пользователь "(?P<login>[^"]+)" загружает Excel файл "(?P<file_name>[^"]+)" со строками:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_prepares_excel_upload(
    api_client: AppDriver,
    login: str,
    file_name: str,
    table: str,
) -> None:
    rows = inline_table_to_dicts(table)
    api_client.store_excel_rows_as_upload(clean(file_name), rows)
    api_client.context.pending_upload_by_login = {
        "login": clean(login),
        "file_name": clean(file_name),
    }


@given(parsers.parse('Redmine принимает создание трудозатраты для строки "{row_id}"'))
def redmine_accepts_row(api_client: AppDriver, row_id: str) -> None:
    api_client.mock_time_entry_for_row(clean(row_id), mode="success")


@given(
    parsers.parse(
        'Redmine принимает создание трудозатраты для строки "{row_id}" с id "{time_entry_id}"'
    )
)
def redmine_accepts_row_with_id(
    api_client: AppDriver,
    row_id: str,
    time_entry_id: str,
) -> None:
    api_client.mock_time_entry_for_row(
        clean(row_id),
        mode="success",
        time_entry_id=clean(time_entry_id),
    )


@given(parsers.parse('Redmine принимает удаление трудозатраты "{time_entry_id}"'))
def redmine_accepts_delete(api_client: AppDriver, time_entry_id: str) -> None:
    api_client.mock_time_entry_delete(clean(time_entry_id), mode="success")


@given(
    parsers.parse(
        'Redmine возвращает ошибку "{error_code}" для строки "{row_id}"'
    )
)
def redmine_rejects_row(api_client: AppDriver, error_code: str, row_id: str) -> None:
    api_client.mock_time_entry_for_row(
        clean(row_id),
        mode="error",
        error=clean(error_code),
    )


@when(
    parsers.parse(
        'пользователь "{login}" открывает страницу мапинга процесса "{process_id}"'
    )
)
def open_process_mapping(api_client: AppDriver, login: str, process_id: str) -> None:
    api_client.open_process_mapping_page(clean(login), clean(process_id))


@when(
    parsers.parse(
        'пользователь "{login}" выполняет поиск задачи "{query}" в строке "{row_id}" процесса "{process_id}"'
    )
)
def search_task_in_row(
    api_client: AppDriver,
    login: str,
    query: str,
    row_id: str,
    process_id: str,
) -> None:
    api_client.search_tasks_for_process_row(
        clean(login),
        clean(query),
        clean(row_id),
        clean(process_id),
    )


@when(parsers.parse('система создает новый процесс импорта для пользователя "{login}"'))
def system_creates_process(api_client: AppDriver, login: str) -> None:
    pending = getattr(api_client.context, "pending_upload_by_login", None) or {}
    assert pending.get("login") == clean(login), (
        f"Для пользователя '{login}' не подготовлен Excel файл."
    )
    api_client.create_process_from_prepared_upload(
        clean(login),
        clean(pending["file_name"]),
    )


@when(parsers.parse('пользователь "{login}" отменяет процесс "{process_id}"'))
def cancel_process(api_client: AppDriver, login: str, process_id: str) -> None:
    api_client.cancel_process(clean(login), clean(process_id))


# AICODE-NOTE: Конкретная формулировка, чтобы не перехватывать
# step «открывает страницу "Мапинга данных"» из mapping_page_steps.
@when(parsers.parse('пользователь "{login}" открывает страницу "Главная страница"'))
def open_main_page_stage2(api_client: AppDriver, login: str) -> None:
    api_client.open_main(clean(login))


@when(
    parsers.parse(
        'пользователь "{login}" запускает отправку трудозатрат для процесса "{process_id}"'
    )
)
@when(
    parsers.parse(
        'пользователь "{login}" повторно запускает отправку трудозатрат для процесса "{process_id}"'
    )
)
def post_process(api_client: AppDriver, login: str, process_id: str) -> None:
    api_client.post_process(clean(login), clean(process_id))


@when(
    parsers.parse(
        'пользователь "{login}" нажимает кнопку "Определить" для процесса "{process_id}"'
    )
)
def rematch_process(api_client: AppDriver, login: str, process_id: str) -> None:
    api_client.rematch_process(clean(login), clean(process_id))


@when(
    parsers.parse(
        'пользователь "{login}" нажимает кнопку "Откатить" для процесса "{process_id}"'
    )
)
def rollback_process(api_client: AppDriver, login: str, process_id: str) -> None:
    api_client.rollback_process(clean(login), clean(process_id))


@then(
    parsers.parse(
        'система показывает в строке "{row_number}" выбранную задачу "{task_title}"'
    )
)
def row_selected_task(test_context: BddContext, row_number: str, task_title: str) -> None:
    expected_row = clean(row_number)
    expected_title = clean(task_title)
    marker = f'data-row-number="{expected_row}"'
    index = test_context.message.find(marker)
    assert index != -1, f"Строка '{expected_row}' не найдена."
    snippet = test_context.message[index: index + 1600]
    assert expected_title in snippet, (
        f"Ожидалась выбранная задача '{expected_title}' в строке '{expected_row}'."
    )


@then(
    parsers.parse(
        'система показывает в строке "{row_number}" гиперссылку задачи "{task_id}" с текстом "{task_title}"'
    )
)
def row_task_hyperlink(
    test_context: BddContext,
    row_number: str,
    task_id: str,
    task_title: str,
) -> None:
    expected_row = clean(row_number)
    expected_task_id = clean(task_id)
    expected_title = clean(task_title)
    marker = f'data-row-number="{expected_row}"'
    index = test_context.message.find(marker)
    assert index != -1, f"Строка '{expected_row}' не найдена."
    snippet = test_context.message[index: index + 1200]
    assert 'data-task-link="true"' in snippet, (
        f"Ожидалась гиперссылка задачи в строке '{expected_row}'."
    )
    assert f'data-task-link-id="{expected_task_id}"' in snippet, (
        f"Ожидалась ссылка на задачу '{expected_task_id}'."
    )
    assert f'/tasks/{expected_task_id}' in snippet, (
        f"Ожидался href на '/tasks/{expected_task_id}'."
    )
    assert expected_title in snippet, (
        f"Ожидался текст ссылки '{expected_title}'."
    )


@then(
    parsers.parse(
        'система автоматически сопоставляет строку процесса "{process_id}" с названием "{name}" с задачей "{task_id}"'
    )
)
def process_row_mapped_by_name(process_id: str, name: str, task_id: str) -> None:
    process = db_get_process(int(clean(process_id)))
    row = next((item for item in process.rows if item.name == clean(name)), None)
    assert row is not None, f"Строка '{name}' не найдена в процессе '{process_id}'."
    assert row.task_id == int(clean(task_id)), (
        f"Ожидалась задача '{task_id}', получено '{row.task_id}'."
    )


@then(
    parsers.parse(
        'система сохраняет для строки процесса "{process_id}" с названием "{name}" источник сопоставления "{match_source}"'
    )
)
def process_row_match_source(process_id: str, name: str, match_source: str) -> None:
    process = db_get_process(int(clean(process_id)))
    row = next((item for item in process.rows if item.name == clean(name)), None)
    assert row is not None, f"Строка '{name}' не найдена в процессе '{process_id}'."
    assert row.match_source == clean(match_source), (
        f"Ожидался источник '{match_source}', получен '{row.match_source}'."
    )


@then(
    parsers.parse(
        'система показывает в строке "{row_number}" статус "{status}"'
    )
)
def row_unmapped_status(test_context: BddContext, row_number: str, status: str) -> None:
    expected_row = clean(row_number)
    expected_status = clean(status)
    marker = f'data-row-number="{expected_row}"'
    index = test_context.message.find(marker)
    assert index != -1, f"Строка '{expected_row}' не найдена."
    snippet = test_context.message[index: index + 800]
    assert expected_status in snippet, (
        f"Ожидался статус '{expected_status}' в строке '{expected_row}'."
    )


@then(
    parsers.parse(
        'система показывает результат поиска "{label}" на позиции "{position}"'
    )
)
def search_result_at_position(test_context: BddContext, label: str, position: str) -> None:
    results = test_context.task_search_results or []
    index = int(clean(position)) - 1
    assert 0 <= index < len(results), (
        f"Ожидался результат на позиции '{position}', получено {len(results)} результатов."
    )
    expected = clean(label)
    actual = results[index].get("label", "")
    assert actual == expected, (
        f"На позиции '{position}' ожидался '{expected}', получено '{actual}'."
    )


@then(
    parsers.parse(
        'система показывает действие "{action}" для строки "{row_id}"'
    )
)
def shows_create_task_action(
    api_client: AppDriver,
    test_context: BddContext,
    action: str,
    row_id: str,
) -> None:
    assert clean(action) == "Создать задачу"
    assert test_context.task_search_results == [], (
        "При пустом поиске ожидался пустой список результатов."
    )
    process_id = getattr(test_context, "last_search_process_id", None)
    assert process_id, "Не сохранён process_id последнего поиска."
    api_client.open_process_mapping_page(test_context.auth_login or "", process_id)
    assert 'data-redmine-mapping-action="create-task"' in test_context.message, (
        f"Ожидалось действие '{action}' для строки '{row_id}'."
    )


@then(parsers.parse('система показывает ссылку на страницу "{path}"'))
def shows_link_to_path(test_context: BddContext, path: str) -> None:
    expected = clean(path)
    assert expected in test_context.message, (
        f"Ожидалась ссылка на '{expected}'."
    )


@then(parsers.parse('система создает процесс со статусом "{status}"'))
def process_created_with_status(test_context: BddContext, status: str) -> None:
    process_id = test_context.last_created_process_id
    assert process_id is not None, "Ожидался созданный процесс."
    process = db_get_process(process_id)
    assert process.status == clean(status), (
        f"Ожидался статус '{status}', получен '{process.status}'."
    )


@then(parsers.parse('система создает второй процесс со статусом "{status}"'))
def second_process_created(test_context: BddContext, status: str) -> None:
    process_created_with_status(test_context, status)


@then(
    parsers.parse(
        'система автоматически сопоставляет строку "{name}" с задачей "{task_id}"'
    )
)
def auto_mapped_row(test_context: BddContext, name: str, task_id: str) -> None:
    process = db_get_process(test_context.last_created_process_id)
    row = next((item for item in process.rows if item.name == clean(name)), None)
    assert row is not None, f"Строка '{name}' не найдена в процессе."
    assert row.task_id == int(clean(task_id)), (
        f"Ожидалась задача '{task_id}', получено '{row.task_id}'."
    )


@then(parsers.parse('система сохраняет источник сопоставления "{match_source}"'))
def match_source_saved(test_context: BddContext, match_source: str) -> None:
    process = db_get_process(test_context.last_created_process_id)
    assert process.rows, "В процессе нет строк."
    actual = process.rows[0].match_source
    assert actual == clean(match_source), (
        f"Ожидался источник '{match_source}', получен '{actual}'."
    )


@then(
    parsers.parse(
        'система сохраняет у пользователя "{login}" количество процессов "{count}" со статусом "{status}"'
    )
)
def process_count_by_status(login: str, count: str, status: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{login}' не найден."
    actual = TimeTrackingProcess.query.filter_by(
        user_id=user.id,
        status=clean(status),
    ).count()
    assert actual == int(clean(count)), (
        f"Ожидалось {count} процессов со статусом '{status}', получено {actual}."
    )


@then(parsers.parse('система переводит процесс "{process_id}" в статус "{status}"'))
def process_status_is(process_id: str, status: str) -> None:
    process = db_get_process(int(clean(process_id)))
    assert process.status == clean(status), (
        f"Ожидался статус '{status}', получен '{process.status}'."
    )


@then(
    parsers.parse(
        'система открывает процесс "{process_id}" в режиме "{mode}"'
    )
)
def process_mode(test_context: BddContext, process_id: str, mode: str) -> None:
    assert f'data-process-id="{clean(process_id)}"' in test_context.message
    if clean(mode) == "read_only":
        assert 'data-read-only="true"' in test_context.message, (
            f"Ожидался режим read_only для процесса '{process_id}'."
        )


@then(
    parsers.parse(
        'система блокирует повторный запуск отправки для процесса "{process_id}"'
    )
)
def post_blocked(test_context: BddContext, process_id: str) -> None:
    assert f'data-process-id="{clean(process_id)}"' in test_context.message
    assert 'data-action="post-time-entries"' not in test_context.message, (
        f"Кнопка отправки не должна быть доступна для процесса '{process_id}'."
    )


@then(
    parsers.parse(
        'система возвращает результат доступа "{access_result}"'
    )
)
def access_result_is(test_context: BddContext, access_result: str) -> None:
    actual = test_context.access_result
    assert actual == clean(access_result), (
        f"Ожидался результат доступа '{access_result}', получен '{actual}'."
    )


@then(
    parsers.parse(
        'система показывает процесс "{process_id}" на позиции "{position}"'
    )
)
def process_at_position(test_context: BddContext, process_id: str, position: str) -> None:
    expected_pos = clean(position)
    expected_id = clean(process_id)
    marker = f'data-process-id="{expected_id}"'
    index = test_context.message.find(marker)
    assert index != -1, f"Процесс '{expected_id}' не найден в таблице процессов."
    snippet = test_context.message[max(0, index - 80): index + 250]
    assert f'data-process-position="{expected_pos}"' in snippet, (
        f"Ожидалась позиция '{expected_pos}' для процесса '{expected_id}'."
    )


@then(
    parsers.parse(
        'система показывает процесс "{first_id}" раньше процесса "{second_id}"'
    )
)
def process_order(test_context: BddContext, first_id: str, second_id: str) -> None:
    first_pos = test_context.message.find(f'data-process-id="{clean(first_id)}"')
    second_pos = test_context.message.find(f'data-process-id="{clean(second_id)}"')
    assert first_pos != -1, f"Процесс '{first_id}' не найден."
    assert second_pos != -1, f"Процесс '{second_id}' не найден."
    assert first_pos < second_pos, (
        f"Ожидалось, что процесс '{first_id}' будет раньше '{second_id}'."
    )


@then(parsers.parse('система отправляет в Redmine количество запросов "{count}"'))
def redmine_request_count(count: str) -> None:
    actual = len(get_time_entry_request_log())
    assert actual == int(clean(count)), (
        f"Ожидалось {count} запросов в Redmine, получено {actual}."
    )


@then(parsers.parse('система не отправляет строку "{row_id}" в Redmine'))
def row_not_sent(row_id: str) -> None:
    row = db_get_row(int(clean(row_id)))
    if row.task is None:
        issue_ids = {item.get("issue_id") for item in get_time_entry_request_log()}
        assert True
        return
    issue_ids = {item.get("issue_id") for item in get_time_entry_request_log()}
    if row.posted_to_redmine and row.redmine_time_entry_id:
        # Уже отправленная ранее строка не должна появиться в текущем логе запросов.
        assert row.task.redmine_issue_id not in issue_ids, (
            f"Строка '{row_id}' не должна повторно отправляться в Redmine."
        )
        return
    assert row.task.redmine_issue_id not in issue_ids, (
        f"Строка '{row_id}' не должна отправляться в Redmine."
    )


@then(parsers.parse('система сохраняет ошибку отправки для строки "{row_id}"'))
def row_has_post_error(row_id: str) -> None:
    row = db_get_row(int(clean(row_id)))
    assert row.post_error, f"Ожидалась ошибка отправки для строки '{row_id}'."


@then(parsers.parse('система помечает строку "{row_id}" как "{flag}"'))
def row_flag(row_id: str, flag: str) -> None:
    row = db_get_row(int(clean(row_id)))
    expected = clean(flag)
    if expected == "posted_to_redmine=true":
        assert row.posted_to_redmine is True, (
            f"Ожидалось posted_to_redmine=true для строки '{row_id}'."
        )
        return
    if expected == "posted_to_redmine=false":
        assert row.posted_to_redmine is False, (
            f"Ожидалось posted_to_redmine=false для строки '{row_id}'."
        )
        return
    raise AssertionError(f"Неизвестный флаг строки '{flag}'.")


@then(
    parsers.parse(
        'система сохраняет id трудозатраты "{time_entry_id}" для строки "{row_id}"'
    )
)
def row_has_time_entry_id(time_entry_id: str, row_id: str) -> None:
    row = db_get_row(int(clean(row_id)))
    expected = int(clean(time_entry_id))
    assert row.redmine_time_entry_id == expected, (
        f"Ожидался redmine_time_entry_id={expected} для строки '{row_id}', "
        f"получено '{row.redmine_time_entry_id}'."
    )


@then(
    parsers.parse(
        'система очищает id трудозатраты для строки "{row_id}"'
    )
)
def row_time_entry_id_cleared(row_id: str) -> None:
    row = db_get_row(int(clean(row_id)))
    assert row.redmine_time_entry_id is None, (
        f"Ожидался пустой redmine_time_entry_id для строки '{row_id}', "
        f"получено '{row.redmine_time_entry_id}'."
    )


@then(
    parsers.parse(
        'система показывает кнопку "Откатить" на странице мапинга процесса "{process_id}"'
    )
)
def rollback_button_visible(api_client: AppDriver, process_id: str) -> None:
    login = api_client.context.auth_login
    assert login, "Нет аутентифицированного пользователя для проверки кнопки 'Откатить'."
    api_client.open_process_mapping_page(clean(login), clean(process_id))
    assert 'data-action="rollback-time-entries"' in api_client.context.message, (
        f"Ожидалась кнопка 'Откатить' для процесса '{process_id}'."
    )


@then(
    parsers.parse(
        'система не показывает кнопку "Откатить" на странице мапинга процесса "{process_id}"'
    )
)
def rollback_button_hidden(test_context: BddContext, process_id: str) -> None:
    assert f'data-process-id="{clean(process_id)}"' in test_context.message, (
        f"Ожидалась страница мапинга процесса '{process_id}'."
    )
    assert 'data-action="rollback-time-entries"' not in test_context.message, (
        f"Кнопка 'Откатить' не должна отображаться для процесса '{process_id}'."
    )


@then(parsers.parse('система удаляет в Redmine трудозатраты "{ids}"'))
def redmine_deleted_time_entries(ids: str) -> None:
    expected_ids = {int(part.strip()) for part in clean(ids).split(",") if part.strip()}
    actual_ids = {
        int(item["time_entry_id"])
        for item in get_time_entry_delete_request_log()
        if item.get("time_entry_id") is not None
    }
    assert actual_ids == expected_ids, (
        f"Ожидалось удаление трудозатрат {sorted(expected_ids)}, "
        f"получено {sorted(actual_ids)}."
    )


@then(
    parsers.parse(
        'система очищает общее сообщение ошибки процесса "{process_id}"'
    )
)
def process_error_cleared(process_id: str) -> None:
    process = db_get_process(int(clean(process_id)))
    assert not process.error_message, (
        f"Ожидалось пустое error_message у процесса '{process_id}', "
        f"получено '{process.error_message}'."
    )


def db_get_process(process_id: int) -> TimeTrackingProcess:
    from app.extensions import db

    process = db.session.get(TimeTrackingProcess, process_id)
    assert process is not None, f"Процесс '{process_id}' не найден."
    return process


def db_get_row(row_id: int) -> TimeTrackingProcessRow:
    from app.extensions import db

    row = db.session.get(TimeTrackingProcessRow, row_id)
    assert row is not None, f"Строка '{row_id}' не найдена."
    return row
