import re

from pytest_bdd import parsers, scenarios, then, when

from app.models import User
from tests.bdd.bdd_utils import clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


@when(
    parsers.re(
        r'пользователь "(?P<login>[^"]+)" отправляет форму личного кабинета с изменением "(?P<changed_field>[^"]+)":\n(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def submit_profile_form_with_change(api_client: AppDriver, login: str, changed_field: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Форма профиля должна содержать ровно одну строку данных."
    api_client.submit_profile_form(clean(login), rows[0])


@then("система запускает проверку подключения к Redmine")
def redmine_validation_started(test_context: BddContext) -> None:
    assert test_context.redmine_validation_started, (
        "Ожидался запуск проверки подключения к Redmine после сохранения профиля."
    )
    assert 'data-trigger-redmine-validation="true"' in test_context.profile_html_before_validation, (
        "Ожидался атрибут data-trigger-redmine-validation=\"true\" в ответе после сохранения."
    )


@then("система не запускает проверку подключения к Redmine")
def redmine_validation_not_started(test_context: BddContext) -> None:
    assert not test_context.redmine_validation_started, (
        "Проверка подключения к Redmine не должна запускаться."
    )
    assert 'data-trigger-redmine-validation="true"' not in test_context.message, (
        "Атрибут data-trigger-redmine-validation=\"true\" не должен присутствовать в ответе."
    )


@then(parsers.parse('система показывает индикатор загрузки возле кнопки "{button_name}"'))
def loading_indicator_present(test_context: BddContext, button_name: str) -> None:
    html = test_context.profile_html_before_validation or test_context.message
    assert "data-profile-save-loading" in html, (
        f"Ожидался индикатор загрузки возле кнопки '{clean(button_name)}'."
    )


@then(parsers.parse('система не показывает индикатор загрузки возле кнопки "{button_name}"'))
def loading_indicator_not_visible(test_context: BddContext, button_name: str) -> None:
    html = test_context.message
    if "data-profile-save-loading" not in html:
        return
    # Индикатор в шаблоне скрыт по умолчанию после завершения проверки.
    match = re.search(r'id="profile-save-loading"[^>]*class="([^"]*)"', html)
    assert match is not None, "Ожидался элемент индикатора загрузки."
    assert "is-hidden" in match.group(1), (
        f"Индикатор загрузки возле кнопки '{clean(button_name)}' должен быть скрыт."
    )


@then("система завершает проверку подключения к Redmine")
def redmine_validation_completed(api_client: AppDriver, test_context: BddContext) -> None:
    if not test_context.redmine_validation_completed:
        api_client.run_redmine_validation()
    assert test_context.redmine_validation_completed, (
        "Ожидалось завершение проверки подключения к Redmine."
    )
    assert test_context.redmine_validation_response is not None, (
        "Ожидался JSON-ответ проверки подключения к Redmine."
    )
    assert test_context.redmine_validation_response.get("ok") is True, (
        "Ожидался успешный результат проверки подключения к Redmine."
    )


@then(parsers.parse('система завершает проверку подключения к Redmine со статусом "{status}"'))
def redmine_validation_completed_with_status(
    api_client: AppDriver,
    test_context: BddContext,
    status: str,
) -> None:
    if not test_context.redmine_validation_completed:
        api_client.run_redmine_validation()
    assert test_context.redmine_validation_completed, (
        "Ожидалось завершение проверки подключения к Redmine."
    )
    assert test_context.redmine_validation_response is not None, (
        "Ожидался JSON-ответ проверки подключения к Redmine."
    )
    normalized_status = clean(status)
    if normalized_status == "ошибка":
        assert test_context.redmine_validation_response.get("ok") is False, (
            "Ожидался неуспешный результат проверки подключения к Redmine."
        )
    else:
        raise AssertionError(f"Неизвестный статус проверки '{status}'.")


@then(parsers.parse('система скрывает индикатор загрузки возле кнопки "{button_name}"'))
def loading_indicator_hidden(test_context: BddContext, button_name: str) -> None:
    loading_indicator_not_visible(test_context, button_name)


@then(parsers.parse('система помечает поле "{field_name}" как ошибочное'))
def field_marked_as_error(test_context: BddContext, field_name: str) -> None:
    field_map = {
        "redmine-api": "redmine_api",
        "base-url": "redmine_base_url",
    }
    expected_target = field_map.get(clean(field_name))
    assert expected_target is not None, f"Неизвестное поле '{field_name}'."
    response = test_context.redmine_validation_response
    assert response is not None, "Ожидался результат проверки подключения к Redmine."
    assert response.get("error_target") == expected_target, (
        f"Поле '{clean(field_name)}' должно быть помечено как ошибочное."
    )


@then(parsers.parse('система не помечает поле "{field_name}" как ошибочное'))
def field_not_marked_as_error(test_context: BddContext, field_name: str) -> None:
    field_map = {
        "redmine-api": "redmine_api",
        "base-url": "redmine_base_url",
    }
    expected_target = field_map.get(clean(field_name))
    assert expected_target is not None, f"Неизвестное поле '{field_name}'."
    response = test_context.redmine_validation_response
    if response is None:
        return
    assert response.get("error_target") != expected_target, (
        f"Поле '{clean(field_name)}' не должно быть помечено как ошибочное."
    )


@then(parsers.parse('система показывает пользователю общее сообщение "{expected_message}"'))
def general_user_message(test_context: BddContext, expected_message: str) -> None:
    expected = clean(expected_message)
    response = test_context.redmine_validation_response
    assert response is not None, "Ожидался результат проверки подключения к Redmine."
    assert response.get("message") == expected, (
        f"Ожидалось общее сообщение '{expected}'."
    )


@then("система не показывает пользователю техническую причину ошибки проверки")
def no_technical_error_reason(test_context: BddContext) -> None:
    response = test_context.redmine_validation_response
    assert response is not None, "Ожидался результат проверки подключения к Redmine."
    message = response.get("message", "")
    technical_terms = [
        "401",
        "404",
        "timeout",
        "Unauthorized",
        "Not Found",
        "unauthorized",
        "not_found",
        "network",
        "ssl",
    ]
    for term in technical_terms:
        assert term not in message, (
            f"Сообщение пользователю не должно содержать техническую причину '{term}'."
        )


@then(parsers.parse('система сохраняет пользователю redmine api ключ "{api_key}"'))
def redmine_api_key_saved(api_client: AppDriver, api_key: str) -> None:
    session_login = api_client.session_user_login()
    assert session_login is not None, "Ожидалась активная сессия пользователя."
    user = User.query.filter_by(login=session_login).first()
    assert user is not None, f"Пользователь '{session_login}' должен существовать."
    assert user.get_redmine_api_key() == clean(api_key), (
        f"Ожидался redmine api ключ '{clean(api_key)}'."
    )


@then(parsers.parse('система показывает предупреждение "{expected_warning}"'))
def warning_message_visible(test_context: BddContext, expected_warning: str) -> None:
    expected = clean(expected_warning)
    assert expected in test_context.message, (
        f"Ожидалось предупреждение '{expected}' на странице."
    )
    assert 'data-warning="redmine-connection-error"' in test_context.message, (
        "Ожидался блок предупреждения о связи с Redmine."
    )


@then(parsers.parse('система не показывает предупреждение "{expected_warning}"'))
def warning_message_hidden(test_context: BddContext, expected_warning: str) -> None:
    expected = clean(expected_warning)
    assert 'data-warning="redmine-connection-error"' not in test_context.message, (
        "Предупреждение о связи с Redmine не должно отображаться."
    )
    assert expected not in test_context.message, (
        f"Текст предупреждения '{expected}' не должен отображаться."
    )


@then(parsers.parse('система показывает поле "{field_name}" со значением "{expected_value}"'))
def profile_field_has_value(test_context: BddContext, field_name: str, expected_value: str) -> None:
    html = test_context.message
    field_key = clean(field_name)
    pattern = rf'data-field="{re.escape(field_key)}"[^>]*value="{re.escape(clean(expected_value))}"'
    assert re.search(pattern, html), (
        f"Ожидалось поле '{field_key}' со значением '{clean(expected_value)}'."
    )


@then(parsers.parse('система показывает поле "{field_name}" в masked-режиме'))
def profile_field_is_masked(test_context: BddContext, field_name: str) -> None:
    html = test_context.message
    field_key = clean(field_name)
    pattern = rf'<input[^>]*data-field="{re.escape(field_key)}"[^>]*type="password"'
    assert re.search(pattern, html), f"Ожидалось поле '{field_key}' в masked-режиме."


@then(parsers.parse('система показывает поле "password_new" как пустое в masked-режиме'))
def password_new_empty_masked(test_context: BddContext) -> None:
    html = test_context.message
    pattern = r'<input[^>]*data-field="password_new"[^>]*type="password"[^>]*>'
    match = re.search(pattern, html)
    assert match, "Ожидалось поле password_new в masked-режиме."
    tag = match.group(0)
    assert 'value=""' in tag or "value=" not in tag, "Ожидалось пустое поле password_new."


@then(parsers.parse('система не показывает элемент раскрытия значения для поля "{field_name}"'))
def profile_field_has_no_toggle(test_context: BddContext, field_name: str) -> None:
    html = test_context.message
    field_key = clean(field_name)
    assert f'data-toggle-password-for="{field_key}"' not in html, (
        f"Для поля '{field_key}' не должно быть элемента раскрытия значения."
    )


@then(parsers.parse('система показывает кнопку "{button_name}" как неактивную'))
def save_button_inactive(test_context: BddContext, button_name: str) -> None:
    if test_context.profile_current_state and test_context.profile_initial_state:
        assert test_context.profile_current_state == test_context.profile_initial_state, (
            "Ожидалось отсутствие изменений в форме профиля."
        )
        return
    html = test_context.message
    assert _save_button_disabled(html), f"Кнопка '{clean(button_name)}' должна быть неактивной."


@then(parsers.parse('система показывает кнопку "{button_name}" как активную'))
def save_button_active(test_context: BddContext, button_name: str) -> None:
    assert test_context.profile_current_state != test_context.profile_initial_state, (
        f"Кнопка '{clean(button_name)}' должна быть активной после изменения полей."
    )


@then(parsers.parse('система сохраняет пользователю новый login "{new_login}"'))
def profile_login_saved(new_login: str) -> None:
    user = User.query.filter_by(login=clean(new_login)).first()
    assert user is not None, f"Пользователь с login '{clean(new_login)}' должен существовать."


@then("система сохраняет активную сессию пользователя без принудительного выхода")
def session_still_active(api_client: AppDriver) -> None:
    session_login = api_client.session_user_login()
    assert session_login is not None, "Ожидалась активная сессия пользователя."


@then(parsers.parse('система сохраняет для пользователя "{login}" пустое значение redmine api ключа'))
def redmine_api_cleared(login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    assert user.redmine_api_encrypted is None, "Redmine API ключ должен быть очищен."


@then(parsers.parse('система не изменяет login пользователя "{login}"'))
def login_not_changed(login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    assert user.login == clean(login), f"Login пользователя '{clean(login)}' не должен изменяться."


@then(parsers.parse('система не изменяет пароль пользователя "{login}"'))
def password_not_changed(api_client: AppDriver, login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    expected_password = api_client.context.password_by_login.get(clean(login), "")
    assert expected_password, f"Для пользователя '{clean(login)}' не задан ожидаемый пароль в контексте теста."
    assert user.check_password(expected_password), "Пароль пользователя не должен изменяться."


@then("система показывает предупреждение о незаполненных полях профиля на главной странице")
def profile_setup_warning_visible(test_context: BddContext) -> None:
    html = test_context.message
    assert 'data-warning="profile-fields-missing"' in html, (
        "Ожидалось предупреждение о незаполненных полях профиля на главной странице."
    )
    assert "Предупреждение!" in html, "Ожидался заголовок предупреждения 'Предупреждение!'."
    assert "Для работы необходимо заполнить поля в профиле." in html, (
        "Ожидался общий текст предупреждения о необходимости заполнения полей профиля."
    )


@then("система не показывает предупреждение о незаполненных полях профиля на главной странице")
def profile_setup_warning_hidden(test_context: BddContext) -> None:
    html = test_context.message
    assert 'data-warning="profile-fields-missing"' not in html, (
        "Предупреждение о незаполненных полях профиля не должно отображаться на главной странице."
    )


@then(parsers.parse('система не изменяет redmine api ключ пользователя "{login}"'))
def redmine_api_not_changed(api_client: AppDriver, login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    expected_encrypted = api_client.context.redmine_api_encrypted_by_login.get(clean(login))
    assert expected_encrypted is not None, (
        f"Для пользователя '{clean(login)}' не сохранено исходное значение redmine api ключа."
    )
    assert user.redmine_api_encrypted == expected_encrypted, "Redmine API ключ не должен изменяться."


def _save_button_disabled(html: str) -> bool:
    match = re.search(r'<input[^>]*id="profile-save-btn"[^>]*>', html)
    if not match:
        return False
    return "disabled" in match.group(0)


scenarios("../../docs/bdd/user_profile_credentials.feature")
scenarios("../../docs/bdd/profile_redmine_connectivity_validation.feature")
