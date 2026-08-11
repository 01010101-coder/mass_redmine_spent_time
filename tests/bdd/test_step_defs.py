from pytest_bdd import parsers, scenarios, then, when

from app.models import User
from tests.bdd.bdd_utils import as_bool, clean, inline_table_to_dicts, normalize_cell
from tests.bdd.driver import AppDriver, BddContext


@when(parsers.parse('пользователь "{login}" выполняет вход с паролем "{password}"'))
def login_with_password(api_client: AppDriver, login: str, password: str) -> None:
    api_client.login(clean(login), clean(password))


@when(parsers.parse('пользователь выполняет вход с логином "{login}" и паролем "{password}"'))
def login_with_credentials(api_client: AppDriver, login: str, password: str) -> None:
    api_client.login(clean(login), clean(password))


@when(parsers.parse('пользователь "{login}" меняет пароль с "{old_password}" на "{new_password}"'))
def change_password(api_client: AppDriver, login: str, old_password: str, new_password: str) -> None:
    api_client.change_password(clean(login), clean(old_password), clean(new_password))


@when(
    parsers.re(
        r'пользователь "(?P<login>[^"]+)" отправляет форму смены пароля с новым паролем "(?P<new_password>[^"]*)" и подтверждением "(?P<confirm_password>[^"]*)"'
    )
)
def submit_change_password(
    api_client: AppDriver,
    login: str,
    new_password: str,
    confirm_password: str,
) -> None:
    api_client.submit_change_password_form(clean(login), clean(new_password), clean(confirm_password))


@when(parsers.re(r'администратор "(?P<admin_login>[^"]+)" создает пользователя:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def admin_creates_user(
    api_client: AppDriver,
    admin_login: str,
    table: str,
) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Шаг создания пользователя должен содержать ровно одну строку данных."
    row = rows[0]
    api_client.create_user_from_admin(
        login=clean(row["login"]),
        temporary_password=clean(row["temporary_password"]),
        role=clean(row["role"]),
    )


@when(parsers.parse('администратор "{admin_login}" запрашивает список пользователей'))
def admin_fetches_users(api_client: AppDriver, admin_login: str) -> None:
    api_client.fetch_admin_users()


@when(parsers.parse('пользователь "{login}" запрашивает список пользователей в admin-панели'))
def user_fetches_admin_users(api_client: AppDriver, login: str) -> None:
    api_client.fetch_admin_users()


@when(parsers.parse('администратор "{admin_login}" сбрасывает пароль пользователя "{target_login}" на "{new_password}"'))
def admin_resets_password(
    api_client: AppDriver,
    admin_login: str,
    target_login: str,
    new_password: str,
) -> None:
    api_client.reset_user_password(clean(target_login), clean(new_password))


@when(parsers.parse('администратор "{admin_login}" запрашивает карточку пользователя "{target_login}"'))
def admin_fetches_user_detail(api_client: AppDriver, admin_login: str, target_login: str) -> None:
    api_client.fetch_user_detail(clean(target_login))


@then(parsers.parse('система завершает аутентификацию пользователя "{login}"'))
def auth_completed(api_client: AppDriver, login: str) -> None:
    session_login = api_client.session_user_login()
    assert session_login == clean(login), (
        f"Ожидалась аутентификация пользователя '{clean(login)}', "
        f"но в сессии находится '{session_login}'."
    )


@then(parsers.parse('система перенаправляет пользователя "{login}" на страницу смены пароля'))
def redirected_to_change_password(test_context: BddContext, login: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ после шага входа."
    assert response.status_code in {301, 302, 303, 307, 308}, (
        f"Ожидался redirect на смену пароля, получен статус {response.status_code}."
    )
    assert test_context.redirect_location.endswith("/auth/change-password"), (
        "Ожидался redirect на '/auth/change-password', "
        f"но получено '{test_context.redirect_location}'."
    )


@then(parsers.parse('система запрещает пользователю "{login}" доступ к основной странице со статусом "{status}"'))
def main_access_forbidden(
    api_client: AppDriver,
    test_context: BddContext,
    login: str,
    status: str,
) -> None:
    response = api_client.client.get("/", follow_redirects=False)
    test_context.response = response
    expected_status = int(clean(status))
    assert response.status_code == expected_status, (
        f"Ожидался статус {expected_status} при обращении к '/', получен {response.status_code}."
    )


@then(parsers.parse('система устанавливает для пользователя "{login}" признак must_change_password в "{flag}"'))
def must_change_password_flag_set(login: str, flag: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать в БД."
    expected_flag = as_bool(flag)
    assert user.must_change_password == expected_flag, (
        f"Ожидалось must_change_password={expected_flag}, получено {user.must_change_password}."
    )


@then(parsers.parse('система перенаправляет пользователя "{login}" на основную страницу'))
def redirected_to_main(test_context: BddContext, login: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ после смены пароля."
    assert response.status_code in {301, 302, 303, 307, 308}, (
        f"Ожидался redirect на основную страницу, получен статус {response.status_code}."
    )
    assert test_context.redirect_location.endswith("/"), (
        f"Ожидался redirect на '/', но получено '{test_context.redirect_location}'."
    )


@then("система показывает единое сообщение об ошибке входа")
def login_error_message_present(test_context: BddContext) -> None:
    assert "Неверный логин или пароль" in test_context.message, (
        "Ожидалось единое сообщение об ошибке входа 'Неверный логин или пароль'."
    )


@then(parsers.parse('система создает пользователя "{login}"'))
def user_created(login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен быть создан."


@then(parsers.parse('система показывает поля "{fields}"'))
def fields_visible(test_context: BddContext, fields: str) -> None:
    expected_fields = [normalize_cell(item.strip().strip('"')) for item in fields.split(",")]
    for field_name in expected_fields:
        assert field_name in test_context.message, (
            f"Ожидалось поле '{field_name}' в ответе admin-панели, но оно не найдено."
        )


@then(parsers.parse('система не показывает поле "{field_name}"'))
def field_hidden(test_context: BddContext, field_name: str) -> None:
    expected_field = clean(field_name)
    assert f">{expected_field}<" not in test_context.message, (
        f"Поле '{expected_field}' не должно отображаться в ответе admin-панели."
    )


scenarios("../../docs/bdd/auth_and_admin.feature")
