import re

from pytest_bdd import given, parsers, scenarios, then, when

from app.models import Activity
from app.redmine.client import get_activities_request_log, normalize_base_url
from tests.bdd.bdd_utils import as_bool, clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


@given(
    parsers.re(
        r'в справочнике activity существуют записи для base url "(?P<base_url>[^"]+)":\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def activity_records_for_base_url(base_url: str, table: str) -> None:
    from app.extensions import db

    normalized_base_url = normalize_base_url(clean(base_url))
    rows = inline_table_to_dicts(table)
    for row in rows:
        db.session.add(
            Activity(
                redmine_id=int(clean(row["redmine_id"])),
                name=clean(row["name"]),
                base_url=normalized_base_url,
                is_active=as_bool(row["is_active"]),
                is_default=as_bool(row["is_default"]),
            )
        )
    db.session.commit()


@given(parsers.re(r'в справочнике activity существуют записи:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def activity_records(table: str) -> None:
    from app.extensions import db

    rows = inline_table_to_dicts(table)
    for row in rows:
        db.session.add(
            Activity(
                redmine_id=int(clean(row["redmine_id"])),
                name=clean(row["name"]),
                base_url=normalize_base_url(clean(row["base_url"])),
                is_active=as_bool(row["is_active"]),
                is_default=as_bool(row["is_default"]),
            )
        )
    db.session.commit()


@given(
    parsers.re(
        r'Redmine endpoint "time_entry_activities" для base url "(?P<base_url>[^"]+)" возвращает:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def setup_redmine_activities_success(
    test_context: BddContext,
    base_url: str,
    table: str,
) -> None:
    rows = inline_table_to_dicts(table)
    activities = [
        {
            "redmine_id": int(clean(row["redmine_id"])),
            "name": clean(row["name"]),
        }
        for row in rows
    ]
    test_context.redmine_activities_mocks[normalize_base_url(clean(base_url))] = {
        "mode": "success",
        "activities": activities,
    }


@given(
    parsers.parse(
        'Redmine endpoint "time_entry_activities" для base url "{base_url}" возвращает ошибку "{error_code}"'
    )
)
def setup_redmine_activities_error(
    test_context: BddContext,
    base_url: str,
    error_code: str,
) -> None:
    test_context.redmine_activities_mocks[normalize_base_url(clean(base_url))] = {
        "mode": "error",
        "error": clean(error_code),
    }


@when(parsers.parse('пользователь "{login}" открывает страницу справочников'))
def open_directories_page(api_client: AppDriver, login: str) -> None:
    api_client.open_directories(clean(login))


@when(parsers.parse('пользователь "{login}" открывает страницу справочника "{directory_name}"'))
def open_directory_page(api_client: AppDriver, login: str, directory_name: str) -> None:
    normalized_name = clean(directory_name)
    if normalized_name.lower() == "activity":
        api_client.open_activities_directory(clean(login))
        return
    raise AssertionError(f"Неизвестный справочник '{directory_name}'.")


@when(parsers.parse('пользователь "{login}" выбирает activity с redmine id "{redmine_id}" как default'))
def select_activity_default(api_client: AppDriver, login: str, redmine_id: str) -> None:
    api_client.select_activity_default(clean(login), redmine_id)


@when(parsers.parse('пользователь "{login}" сохраняет состояние справочника "{directory_name}"'))
def save_directory_state(api_client: AppDriver, login: str, directory_name: str) -> None:
    normalized_name = clean(directory_name)
    if normalized_name.lower() == "activity":
        api_client.save_activities_directory(clean(login))
        return
    raise AssertionError(f"Неизвестный справочник '{directory_name}'.")


@then(parsers.parse('система выполняет запрос Redmine "{endpoint}"'))
def redmine_request_performed(endpoint: str) -> None:
    expected = clean(endpoint)
    request_log = get_activities_request_log()
    assert expected in request_log, (
        f"Ожидался запрос Redmine '{expected}', но журнал запросов: {request_log}."
    )


@then(parsers.parse('система не выполняет запрос Redmine "{endpoint}"'))
def redmine_request_not_performed(endpoint: str) -> None:
    expected = clean(endpoint)
    request_log = get_activities_request_log()
    assert expected not in request_log, (
        f"Запрос Redmine '{expected}' не должен выполняться, но журнал: {request_log}."
    )


@then(
    parsers.parse(
        'система сохраняет activity с redmine id "{redmine_id}" и именем "{name}" для base url "{base_url}"'
    )
)
def activity_saved(redmine_id: str, name: str, base_url: str) -> None:
    activity = Activity.query.filter_by(
        redmine_id=int(clean(redmine_id)),
        base_url=normalize_base_url(clean(base_url)),
    ).first()
    assert activity is not None, "Ожидалась сохраненная activity."
    assert activity.name == clean(name), f"Ожидалось имя activity '{clean(name)}'."


@then(
    parsers.parse(
        'система создает activity с redmine id "{redmine_id}" и именем "{name}" для base url "{base_url}"'
    )
)
def activity_created(redmine_id: str, name: str, base_url: str) -> None:
    activity_saved(redmine_id, name, base_url)


@then(
    parsers.parse(
        'система помечает activity с redmine id "{redmine_id}" и base url "{base_url}" как "{flag}"'
    )
)
def activity_flag_set(redmine_id: str, base_url: str, flag: str) -> None:
    activity = Activity.query.filter_by(
        redmine_id=int(clean(redmine_id)),
        base_url=normalize_base_url(clean(base_url)),
    ).first()
    assert activity is not None, "Ожидалась activity для проверки флага."
    normalized_flag = clean(flag)
    if normalized_flag == "is_active=false":
        assert activity.is_active is False, "Ожидался is_active=false."
    elif normalized_flag == "is_active=true":
        assert activity.is_active is True, "Ожидался is_active=true."
    else:
        raise AssertionError(f"Неизвестный флаг '{flag}'.")


@then(parsers.parse('система показывает пользователю сообщение "{expected_message}"'))
def user_message_present(test_context: BddContext, expected_message: str) -> None:
    expected = clean(expected_message)
    assert expected in test_context.message, (
        f"Ожидалось сообщение '{expected}', но оно отсутствует в ответе."
    )


@then(parsers.parse('система показывает элемент справочника "{directory_name}"'))
def directory_item_visible(test_context: BddContext, directory_name: str) -> None:
    expected = clean(directory_name)
    assert f'data-directory-item="{expected}"' in test_context.message, (
        f"Ожидался элемент справочника '{expected}'."
    )


@then(parsers.parse('система показывает колонку "{column_name}"'))
def column_visible(test_context: BddContext, column_name: str) -> None:
    expected = clean(column_name)
    assert f'data-column="{expected}"' in test_context.message, (
        f"Ожидалась колонка '{expected}'."
    )


@then(parsers.re(r'система (?P<visibility>показывает|не показывает) колонку "(?P<column_name>[^"]+)"'))
def column_visibility(
    test_context: BddContext,
    visibility: str,
    column_name: str,
) -> None:
    expected = clean(column_name)
    marker = f'data-column="{expected}"'
    if visibility == "показывает":
        assert marker in test_context.message, f"Ожидалась колонка '{expected}'."
    else:
        assert marker not in test_context.message, f"Колонка '{expected}' не должна отображаться."


@then(parsers.parse('система отображает "{rows_count}" записей в таблице activity'))
def activities_rows_count(test_context: BddContext, rows_count: str) -> None:
    expected_count = int(clean(rows_count))
    actual_count = len(re.findall(r'data-activity-row="true"', test_context.message))
    assert actual_count == expected_count, (
        f"Ожидалось {expected_count} записей activity, получено {actual_count}."
    )


@then(
    parsers.parse(
        'система устанавливает "{flag}" для activity с redmine id "{redmine_id}" и base url "{base_url}"'
    )
)
def activity_default_flag(redmine_id: str, base_url: str, flag: str) -> None:
    activity = Activity.query.filter_by(
        redmine_id=int(clean(redmine_id)),
        base_url=normalize_base_url(clean(base_url)),
    ).first()
    assert activity is not None, "Ожидалась activity для проверки is_default."
    normalized_flag = clean(flag)
    if normalized_flag == "is_default=true":
        assert activity.is_default is True, "Ожидался is_default=true."
    elif normalized_flag == "is_default=false":
        assert activity.is_default is False, "Ожидался is_default=false."
    else:
        raise AssertionError(f"Неизвестный флаг '{flag}'.")


scenarios("../../docs/bdd/directories_activities.feature")
