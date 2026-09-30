from datetime import datetime

from pytest_bdd import given, parsers, then, when

from app.models import User
from tests.bdd.bdd_utils import as_bool, clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


@given(parsers.re(r'в системе существует пользователь:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def user_exists(api_client: AppDriver, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert rows, "Ожидалась минимум одна строка пользователя в таблице Given."
    for row in rows:
        login = clean(row["login"])
        existing_user = User.query.filter_by(login=login).first()
        if existing_user:
            continue
        api_client.create_user(
            login=login,
            role=clean(row["role"]),
            must_change_password=as_bool(row["must_change_password"]),
            is_active=as_bool(row["is_active"]),
        )


@given(parsers.parse('у пользователя "{login}" задан временный пароль "{password}"'))
@given(parsers.parse('у пользователя "{login}" задан пароль "{password}"'))
def set_user_password(api_client: AppDriver, login: str, password: str) -> None:
    api_client.set_password(clean(login), clean(password))


@given(parsers.parse('пользователь "{login}" аутентифицирован в системе'))
def user_authenticated(api_client: AppDriver, login: str) -> None:
    api_client.force_auth_as(clean(login))


@given(parsers.parse('состояние сессии пользователя "{login}" установлено как "{session_state}"'))
def set_session_state(api_client: AppDriver, login: str, session_state: str) -> None:
    api_client.set_session_state(clean(login), clean(session_state))


@given(parsers.parse('у пользователя "{login}" сохранен redmine api ключ "{api_key}"'))
def set_redmine_api_key(api_client: AppDriver, login: str, api_key: str) -> None:
    api_client.set_redmine_api_key(clean(login), clean(api_key))


@given(parsers.parse('у пользователя "{login}" сохранен base url "{base_url}"'))
def set_redmine_base_url(api_client: AppDriver, login: str, base_url: str) -> None:
    api_client.set_redmine_base_url(clean(login), clean(base_url))


@given(
    parsers.parse(
        'внешняя проверка Redmine для пользователя "{login}" настроена на успешный ответ "{status}"'
    )
)
def setup_redmine_mock_success(api_client: AppDriver, login: str, status: str) -> None:
    api_client.context.redmine_mock = {"mode": "success", "status": clean(status)}


@given(
    parsers.parse(
        'внешняя проверка Redmine для пользователя "{login}" настроена на ошибку "{error_code}"'
    )
)
def setup_redmine_mock_error(api_client: AppDriver, login: str, error_code: str) -> None:
    api_client.context.redmine_mock = {"mode": "error", "error": clean(error_code)}


@given(parsers.parse('успешный ответ Redmine issue "{issue_id}" с названием "{title}"'))
def setup_redmine_issue_success(test_context: BddContext, issue_id: str, title: str) -> None:
    test_context.redmine_issue_mocks[int(clean(issue_id))] = {
        "mode": "success",
        "title": clean(title),
    }


@given(parsers.parse('статус проверки Redmine пользователя "{login}" равен "{status}"'))
def set_redmine_connection_status(login: str, status: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    normalized_status = clean(status)
    if normalized_status == "error":
        user.redmine_connection_ok = False
        user.redmine_connection_error_code = "network"
    elif normalized_status == "ok":
        user.redmine_connection_ok = True
        user.redmine_connection_error_code = None
    else:
        raise AssertionError(f"Неизвестный статус проверки Redmine '{status}'.")
    user.redmine_connection_checked_at = datetime.utcnow()
    from app.extensions import db

    db.session.commit()


@given(parsers.parse('пользователь "{login}" открыл страницу личного кабинета'))
def profile_page_opened(api_client: AppDriver, login: str) -> None:
    api_client.open_profile(clean(login))


@when(parsers.parse('пользователь "{login}" открывает страницу личного кабинета'))
def open_profile_page(api_client: AppDriver, login: str) -> None:
    api_client.open_profile(clean(login))


@when(parsers.parse('пользователь "{login}" открывает главную страницу'))
def open_main_page(api_client: AppDriver, login: str) -> None:
    api_client.open_main(clean(login))


@when(parsers.parse('пользователь "{login}" открывает страницу "{page_name}"'))
def open_named_page(api_client: AppDriver, login: str, page_name: str) -> None:
    normalized_page = clean(page_name)
    if normalized_page == "Задачи":
        api_client.open_tasks_page(clean(login))
        return
    raise AssertionError(f"Неизвестная страница '{page_name}'.")


@when(parsers.parse('пользователь "{login}" запускает перепроверку подключения к Redmine с главной страницы'))
def recheck_redmine_connection_from_main(api_client: AppDriver, login: str) -> None:
    api_client.recheck_redmine_connection_from_main(clean(login))


@when(parsers.parse('пользователь "{login}" выполняет успешный запрос задачи Redmine по номеру "{issue_id}"'))
def run_redmine_issue_lookup(api_client: AppDriver, login: str, issue_id: str) -> None:
    api_client.run_redmine_issue_lookup(clean(login), clean(issue_id))


@when(parsers.parse('пользователь "{login}" запрашивает личный кабинет пользователя "{target_login}"'))
def open_other_user_profile(api_client: AppDriver, login: str, target_login: str) -> None:
    api_client.open_profile_for_user(clean(login), clean(target_login))


@when(parsers.parse('пользователь "{login}" изменяет поле "{field_name}" на значение "{new_value}"'))
def change_profile_field(api_client: AppDriver, login: str, field_name: str, new_value: str) -> None:
    api_client.change_profile_field(clean(login), field_name, new_value)


@when(parsers.parse('пользователь "{login}" возвращает поле "{field_name}" к значению "{value}"'))
def reset_profile_field(api_client: AppDriver, login: str, field_name: str, value: str) -> None:
    api_client.change_profile_field(clean(login), field_name, value)


@when(parsers.re(r'пользователь "(?P<login>[^"]+)" отправляет форму личного кабинета:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def submit_profile_form(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Форма профиля должна содержать ровно одну строку данных."
    api_client.submit_profile_form(clean(login), rows[0])


@then(parsers.parse('система возвращает статус "{expected_status}"'))
def assert_response_status(test_context: BddContext, expected_status: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ, но шаг When не сохранил response."
    expected = int(clean(expected_status))
    assert response.status_code == expected, (
        f"Ожидался HTTP-статус {expected}, получен {response.status_code}."
    )


@then(parsers.parse('система показывает сообщение "{expected_message}"'))
def message_present(test_context: BddContext, expected_message: str) -> None:
    expected = clean(expected_message)
    assert expected in test_context.message, (
        f"Ожидалось сообщение '{expected}', но оно отсутствует в ответе."
    )


@then(parsers.parse('система не показывает сообщение "{expected_message}"'))
def message_not_present(test_context: BddContext, expected_message: str) -> None:
    expected = clean(expected_message)
    assert expected not in test_context.message, (
        f"Сообщение '{expected}' не должно отображаться в ответе."
    )


@then(parsers.parse('система сохраняет пользователю base url "{base_url}"'))
def base_url_saved(api_client: AppDriver, base_url: str) -> None:
    session_login = api_client.session_user_login()
    assert session_login is not None, "Ожидалась активная сессия пользователя."
    user = User.query.filter_by(login=session_login).first()
    assert user is not None, f"Пользователь '{session_login}' должен существовать."
    assert user.redmine_base_url == clean(base_url), (
        f"Ожидался base url '{clean(base_url)}'."
    )


@then(parsers.parse('система перенаправляет пользователя "{login}" на страницу входа'))
def redirected_to_login(test_context: BddContext, login: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ."
    assert response.status_code in {301, 302, 303, 307, 308}, (
        f"Ожидался redirect на страницу входа, получен статус {response.status_code}."
    )
    assert "/auth/login" in test_context.redirect_location, (
        f"Ожидался redirect на '/auth/login', получено '{test_context.redirect_location}'."
    )


# AICODE-NOTE: Шаг используется как auth_and_admin.feature (создание/сброс пароля), так
# и user_profile_credentials.feature (смена пароля из личного кабинета) — вынесен сюда,
# чтобы не дублировать одинаковую реализацию в двух step-def файлах.
@then(parsers.parse('система сохраняет для пользователя "{login}" только hash нового пароля'))
@then(parsers.parse('система сохраняет для пользователя "{login}" только hash пароля'))
def only_password_hash_stored(test_context: BddContext, login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать в БД."
    raw_password = test_context.password_by_login.get(clean(login), "")
    assert user.password_hash, "Поле password_hash не должно быть пустым."
    assert user.password_hash != raw_password, (
        "В БД обнаружен пароль в открытом виде, ожидалось хранение только hash."
    )


# AICODE-NOTE: Общая навигация используется и в tasks_management.feature, и в
# directories_activities.feature — вынесена сюда, чтобы не дублировать в обоих файлах.
@then(parsers.parse('система показывает в меню пункт "{menu_item}"'))
def menu_item_visible(test_context: BddContext, menu_item: str) -> None:
    mapping = {
        "Главная страница": "main",
        "Задачи": "tasks",
        "Личный кабинет": "profile",
        "Справочники": "directories",
    }
    nav_key = mapping.get(clean(menu_item))
    assert nav_key is not None, f"Неизвестный пункт меню '{menu_item}'."
    assert f'data-nav-item="{nav_key}"' in test_context.message, (
        f"Ожидался пункт меню '{clean(menu_item)}'."
    )


@then(parsers.parse('система отображает пункт "{first_item}" после пункта "{second_item}"'))
def menu_item_order(test_context: BddContext, first_item: str, second_item: str) -> None:
    mapping = {
        "Главная страница": "main",
        "Задачи": "tasks",
        "Личный кабинет": "profile",
        "Справочники": "directories",
    }
    first_key = mapping.get(clean(first_item))
    second_key = mapping.get(clean(second_item))
    assert first_key is not None and second_key is not None, "Неизвестный пункт меню."
    html = test_context.message
    first_pos = html.find(f'data-nav-item="{first_key}"')
    second_pos = html.find(f'data-nav-item="{second_key}"')
    assert first_pos != -1 and second_pos != -1, "Ожидались оба пункта меню в HTML."
    assert first_pos > second_pos, (
        f"Пункт '{clean(first_item)}' должен отображаться после '{clean(second_item)}'."
    )
