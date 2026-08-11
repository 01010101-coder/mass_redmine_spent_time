from decimal import Decimal
import re

from pytest_bdd import given, parsers, scenarios, then, when

from app.extensions import db
from app.models import Activity, Task, TaskAlias, User
from app.redmine.client import normalize_base_url
from tests.bdd.bdd_utils import as_bool, clean, inline_table_to_dicts
from tests.bdd.driver import AppDriver, BddContext


def _default_base_url() -> str:
    return "https://redmine.test.local"


def _ensure_user_base_url(user: User) -> str:
    base_url = normalize_base_url(user.redmine_base_url or _default_base_url())
    if not user.redmine_base_url:
        user.redmine_base_url = base_url
        db.session.commit()
    return base_url


def _ensure_activity(
    *,
    base_url: str,
    redmine_id: int | None = None,
    name: str,
) -> Activity:
    query = Activity.query.filter_by(base_url=base_url, name=name)
    if redmine_id is not None:
        query = Activity.query.filter_by(base_url=base_url, redmine_id=redmine_id)
    activity = query.first()
    if activity is None:
        activity = Activity(
            redmine_id=redmine_id or (Activity.query.count() + 100),
            name=name,
            base_url=base_url,
            is_active=True,
            is_default=False,
        )
        db.session.add(activity)
        db.session.commit()
    return activity


@given(parsers.re(r'у пользователя "(?P<login>[^"]+)" сохранены activity:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def user_activities(login: str, table: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    base_url = _ensure_user_base_url(user)
    rows = inline_table_to_dicts(table)
    for row in rows:
        db.session.add(
            Activity(
                redmine_id=int(clean(row["activity_id"])),
                name=clean(row["activity_name"]),
                base_url=base_url,
                is_active=as_bool(row.get("is_active", "true")),
                is_default=as_bool(row.get("is_default", "false")),
            )
        )
    db.session.commit()


@given(
    parsers.re(
        r'в системе существует задача пользователя (?P<raw_login>.+?):\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def user_task_exists(raw_login: str, table: str) -> None:
    login = clean(raw_login)
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    base_url = _ensure_user_base_url(user)
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Ожидалась одна строка задачи."
    row = rows[0]

    activity_name = clean(row.get("activity_name", "Разработка"))
    activity = _ensure_activity(base_url=base_url, name=activity_name)

    task_kwargs = {
        "user_id": user.id,
        "redmine_issue_id": int(clean(row["redmine_issue_id"])),
        "redmine_issue_title": clean(row["redmine_issue_title"]),
        "activity_id": activity.id,
        "hours": Decimal(clean(row.get("hours", "1"))),
        "comment": clean(row.get("comment", "")) or None,
        "is_archived": as_bool(row.get("is_archived", "false")),
    }
    if "task_id" in row:
        task_kwargs["id"] = int(clean(row["task_id"]))
    db.session.add(Task(**task_kwargs))
    db.session.commit()


@given(parsers.re(r'у задачи "(?P<task_id>[^"]+)" существует alias:\n(?P<table>(?:\s*\|[^\n]*\n?)*)'))
def task_alias_exists(task_id: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Ожидалась одна строка alias."
    row = rows[0]
    alias_kwargs = {
        "task_id": int(clean(task_id)),
        "alias": clean(row["alias"]),
    }
    if "alias_id" in row:
        alias_kwargs["id"] = int(clean(row["alias_id"]))
    db.session.add(TaskAlias(**alias_kwargs))
    db.session.commit()


@given(parsers.parse('Redmine по номеру задачи "{issue_id}" возвращает название "{title}"'))
def redmine_issue_success(test_context: BddContext, issue_id: str, title: str) -> None:
    test_context.redmine_issue_mocks[int(clean(issue_id))] = {
        "mode": "success",
        "title": clean(title),
    }


@given(parsers.parse('Redmine по номеру задачи "{issue_id}" возвращает ошибку "{error_type}"'))
def redmine_issue_error(test_context: BddContext, issue_id: str, error_type: str) -> None:
    test_context.redmine_issue_mocks[int(clean(issue_id))] = {
        "mode": "error",
        "error": clean(error_type),
    }


@given(parsers.parse('пользователь "{login}" открыл форму создания задачи'))
@when(parsers.parse('пользователь "{login}" открывает форму создания задачи'))
def task_create_form_opened(api_client: AppDriver, login: str) -> None:
    api_client.open_task_create_form(clean(login))


@given(parsers.parse('в форме создания задачи номер redmine установлен как "{issue_id}"'))
def task_form_issue_set(api_client: AppDriver, issue_id: str) -> None:
    api_client.set_task_form_issue_number(clean(issue_id))


@given(parsers.parse('в форме создания задачи автоматически отображается название "{title}"'))
def task_form_title_set(test_context: BddContext, title: str) -> None:
    assert test_context.task_form_state.get("redmine_issue_title") == clean(title), (
        f"Ожидалось название '{clean(title)}'."
    )


@when(parsers.parse('пользователь "{login}" открывает страницу "{page_name}"'))
def open_named_page(api_client: AppDriver, login: str, page_name: str) -> None:
    normalized_page = clean(page_name)
    if normalized_page == "Задачи":
        api_client.open_tasks_page(clean(login))
        return
    raise AssertionError(f"Неизвестная страница '{page_name}'.")


@when(parsers.parse('пользователь "{login}" изменяет номер задачи redmine на "{issue_id}"'))
def change_task_issue_number(api_client: AppDriver, login: str, issue_id: str) -> None:
    api_client.change_task_form_issue_number(clean(issue_id))


@when(
    parsers.re(
        r'пользователь "(?P<login>[^"]+)" отправляет форму создания задачи:\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def submit_task_create_form(api_client: AppDriver, login: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Форма создания задачи должна содержать одну строку данных."
    api_client.submit_task_create_form(clean(login), rows[0])



@when(
    parsers.re(
        r'пользователь "(?P<login>[^"]+)" обновляет задачу "(?P<task_id>[^"]+)":\n'
        r'(?P<table>(?:\s*\|[^\n]*\n?)*)'
    )
)
def update_task(api_client: AppDriver, login: str, task_id: str, table: str) -> None:
    rows = inline_table_to_dicts(table)
    assert len(rows) == 1, "Форма обновления задачи должна содержать одну строку данных."
    api_client.update_task(clean(login), clean(task_id), rows[0])


@when(parsers.parse('пользователь "{login}" добавляет alias "{alias}" в задачу "{task_id}"'))
def add_task_alias(api_client: AppDriver, login: str, alias: str, task_id: str) -> None:
    api_client.add_task_alias(clean(login), clean(task_id), clean(alias))


@when(parsers.parse('пользователь "{login}" удаляет alias "{alias_id}" у задачи "{task_id}"'))
def delete_task_alias(api_client: AppDriver, login: str, alias_id: str, task_id: str) -> None:
    api_client.delete_task_alias(clean(login), clean(task_id), clean(alias_id))


@when(parsers.parse('пользователь "{login}" архивирует задачу "{task_id}"'))
def archive_task(api_client: AppDriver, login: str, task_id: str) -> None:
    api_client.archive_task(clean(login), clean(task_id))


@when(parsers.parse('пользователь "{login}" удаляет задачу "{task_id}"'))
def delete_task(api_client: AppDriver, login: str, task_id: str) -> None:
    api_client.delete_task(clean(login), clean(task_id))


@when(parsers.parse('пользователь "{login}" открывает карточку задачи "{task_id}"'))
def open_task_detail(api_client: AppDriver, login: str, task_id: str) -> None:
    api_client.open_task_detail(clean(login), clean(task_id))


@then(parsers.parse('система показывает колонку "{column_name}" в таблице задач'))
def task_column_visible(test_context: BddContext, column_name: str) -> None:
    expected = clean(column_name)
    assert f'data-column="{expected}"' in test_context.message, (
        f"Ожидалась колонка '{expected}'."
    )


@then(
    parsers.parse(
        'система показывает задачу с названием "{title}" и номером redmine "{issue_id}"'
    )
)
def task_visible_in_list(test_context: BddContext, title: str, issue_id: str) -> None:
    expected_title = clean(title)
    expected_issue_id = clean(issue_id)
    assert f'data-task-title="{expected_title}"' in test_context.message, (
        f"Ожидалась задача с названием '{expected_title}'."
    )
    assert f'data-task-redmine-id="{expected_issue_id}"' in test_context.message, (
        f"Ожидался номер redmine '{expected_issue_id}'."
    )


@then(parsers.parse('система показывает задачу "{title}"'))
def task_title_visible(test_context: BddContext, title: str) -> None:
    expected = clean(title)
    assert expected in test_context.message, (
        f"Ожидалась задача '{expected}'."
    )


@then(parsers.parse('система не показывает задачу "{title}"'))
def task_title_not_visible(test_context: BddContext, title: str) -> None:
    expected = clean(title)
    assert expected not in test_context.message, (
        f"Задача '{expected}' не должна отображаться."
    )


@then(parsers.parse('система создает задачу пользователя "{login}" с номером redmine "{issue_id}"'))
def task_created(login: str, issue_id: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    task = Task.query.filter_by(
        user_id=user.id,
        redmine_issue_id=int(clean(issue_id)),
    ).first()
    assert task is not None, "Ожидалась созданная задача."


@then(parsers.parse('система сохраняет название задачи "{title}"'))
def task_title_saved(title: str) -> None:
    task = Task.query.filter_by(redmine_issue_title=clean(title)).first()
    assert task is not None, f"Ожидалось название задачи '{clean(title)}'."


@then(parsers.parse('система сохраняет часы "{hours}"'))
def task_hours_saved(hours: str) -> None:
    expected = Decimal(clean(hours))
    task = Task.query.order_by(Task.id.desc()).first()
    assert task is not None, "Ожидалась задача с сохраненными часами."
    assert task.hours == expected, f"Ожидались часы '{expected}'."


@then(parsers.parse('пользователь "{login}" перенаправляется в карточку созданной задачи'))
@then(parsers.parse('система перенаправляет пользователя "{login}" в карточку созданной задачи'))
def redirected_to_created_task(test_context: BddContext, login: str) -> None:
    response = test_context.response
    assert response is not None, "Ожидался HTTP-ответ."
    assert response.status_code in {301, 302, 303, 307, 308}, (
        f"Ожидался redirect, получен статус {response.status_code}."
    )
    assert "/tasks/" in test_context.redirect_location, (
        f"Ожидался redirect в карточку задачи, получено '{test_context.redirect_location}'."
    )


@then(parsers.parse('система подсвечивает поле "{field_name}" как "{state}"'))
def field_highlighted(test_context: BddContext, field_name: str, state: str) -> None:
    assert clean(state) == "ошибка", f"Неизвестное состояние поля '{state}'."
    mapping = {
        "Номер задачи в redmine": "redmine_issue_id",
    }
    field_key = mapping.get(clean(field_name))
    assert field_key is not None, f"Неизвестное поле '{field_name}'."
    assert f'data-field-error="{field_key}"' in test_context.message, (
        f"Ожидалась подсветка ошибки для поля '{clean(field_name)}'."
    )


@then(parsers.parse('система показывает сообщение ошибки "{expected_message}"'))
def error_message_present(test_context: BddContext, expected_message: str) -> None:
    expected = clean(expected_message)
    assert expected in test_context.message, (
        f"Ожидалось сообщение ошибки '{expected}'."
    )


@then(parsers.parse('система не создает новую задачу пользователя "{login}"'))
def task_not_created(login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    count = Task.query.filter_by(user_id=user.id).count()
    assert count == 0, "Новая задача не должна быть создана."


@then(parsers.parse('система очищает поле "{field_name}"'))
def field_cleared(test_context: BddContext, field_name: str) -> None:
    if clean(field_name) == "Название задачи":
        assert test_context.task_form_state.get("redmine_issue_title") == "", (
            "Поле 'Название задачи' должно быть очищено."
        )
        return
    raise AssertionError(f"Неизвестное поле '{field_name}'.")


@then(
    parsers.parse(
        'система получает из Redmine название "{title}" для номера "{issue_id}"'
    )
)
def redmine_title_fetched(api_client: AppDriver, test_context: BddContext, title: str, issue_id: str) -> None:
    api_client.fetch_pending_task_issue_title()
    assert test_context.task_form_state.get("redmine_issue_id") == clean(issue_id), (
        f"Ожидался запрос для номера '{clean(issue_id)}'."
    )
    assert test_context.task_form_state.get("redmine_issue_title") == clean(title), (
        f"Ожидалось название '{clean(title)}'."
    )


@then(parsers.parse('система заполняет поле "{field_name}" значением "{value}"'))
def field_filled(test_context: BddContext, field_name: str, value: str) -> None:
    expected = clean(value)
    if clean(field_name) == "Название задачи":
        assert test_context.task_form_state.get("redmine_issue_title") == expected, (
            f"Ожидалось значение '{expected}'."
        )
        return
    if clean(field_name) == "Activity":
        select_match = re.search(
            r'<select[^>]*data-field="activity_id"[^>]*>(.*?)</select>',
            test_context.message or "",
            flags=re.IGNORECASE | re.DOTALL,
        )
        assert select_match is not None, "Поле Activity не найдено на форме создания задачи."
        selected_values = [
            option_text.strip()
            for option_attrs, option_text in re.findall(
                r'<option([^>]*)>(.*?)</option>',
                select_match.group(1),
                flags=re.IGNORECASE | re.DOTALL,
            )
            if "selected" in option_attrs.lower()
        ]
        assert selected_values, "В поле Activity нет выбранного значения."
        assert selected_values[0] == expected, (
            f"Ожидалась Activity '{expected}', получено '{selected_values[0]}'."
        )
        return
    raise AssertionError(f"Неизвестное поле '{field_name}'.")


@then(parsers.parse('система возвращает результат валидации часов "{expected_result}"'))
def hours_validation_result(test_context: BddContext, expected_result: str) -> None:
    expected = clean(expected_result)
    if expected == "accepted":
        response = test_context.response
        assert response is not None, "Ожидался HTTP-ответ."
        assert response.status_code in {301, 302, 303, 307, 308}, (
            "Ожидался успешный redirect после сохранения."
        )
        return
    assert f'data-hours-validation="{expected}"' in test_context.message, (
        f"Ожидался результат валидации часов '{expected}'."
    )


@then(parsers.parse('система сохраняет номер redmine "{issue_id}" для задачи "{task_id}"'))
def task_issue_saved(issue_id: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    assert task.redmine_issue_id == int(clean(issue_id)), (
        f"Ожидался номер redmine '{clean(issue_id)}'."
    )


@then(parsers.parse('система сохраняет название задачи "{title}" для задачи "{task_id}"'))
def task_title_saved_for_task(title: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    assert task.redmine_issue_title == clean(title), (
        f"Ожидалось название '{clean(title)}'."
    )


@then(parsers.parse('система сохраняет activity "{activity_name}" для задачи "{task_id}"'))
def task_activity_saved(activity_name: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    assert task.activity is not None, "Ожидалась связанная activity."
    assert task.activity.name == clean(activity_name), (
        f"Ожидалась activity '{clean(activity_name)}'."
    )


@then(parsers.parse('система сохраняет часы "{hours}" для задачи "{task_id}"'))
def task_hours_saved_for_task(hours: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    assert task.hours == Decimal(clean(hours)), (
        f"Ожидались часы '{clean(hours)}'."
    )


@then(parsers.parse('система сохраняет комментарий "{comment}" для задачи "{task_id}"'))
def task_comment_saved(comment: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    assert task.comment == clean(comment), (
        f"Ожидался комментарий '{clean(comment)}'."
    )


@then(
    parsers.parse(
        'система не разрешает пользователю "{login}" редактировать поле "{field_name}" вручную'
    )
)
def field_not_editable(test_context: BddContext, login: str, field_name: str) -> None:
    assert clean(field_name) == "Название задачи", f"Неизвестное поле '{field_name}'."
    assert 'data-manual-edit-forbidden="true"' in test_context.message, (
        "Поле 'Название задачи' должно быть недоступно для ручного редактирования."
    )


@then(parsers.parse('система создает alias "{alias}" для задачи "{task_id}"'))
def alias_created(alias: str, task_id: str) -> None:
    record = TaskAlias.query.filter_by(
        task_id=int(clean(task_id)),
        alias=clean(alias),
    ).first()
    assert record is not None, f"Ожидался alias '{clean(alias)}'."


@then(parsers.parse('система отображает alias "{alias}" в карточке задачи "{task_id}"'))
def alias_visible(test_context: BddContext, alias: str, task_id: str) -> None:
    expected = clean(alias)
    assert expected in test_context.message, (
        f"Ожидался alias '{expected}' в карточке задачи."
    )
    assert f'data-task-id="{clean(task_id)}"' in test_context.message, (
        f"Ожидалась карточка задачи '{clean(task_id)}'."
    )


@then(parsers.parse('система удаляет alias "{alias_id}" у задачи "{task_id}"'))
def alias_deleted(alias_id: str, task_id: str) -> None:
    record = db.session.get(TaskAlias, int(clean(alias_id)))
    assert record is None, f"Alias '{clean(alias_id)}' должен быть удален."


@then(parsers.parse('система не отображает alias "{alias}" в карточке задачи "{task_id}"'))
def alias_not_visible(test_context: BddContext, alias: str, task_id: str) -> None:
    expected = clean(alias)
    assert expected not in test_context.message, (
        f"Alias '{expected}' не должен отображаться."
    )


@then(parsers.parse('система устанавливает "{flag}" для задачи "{task_id}"'))
def task_flag_set(flag: str, task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is not None, "Ожидалась задача."
    if clean(flag) == "is_archived=true":
        assert task.is_archived is True, "Ожидался is_archived=true."
        return
    raise AssertionError(f"Неизвестный флаг '{flag}'.")


@then(parsers.parse('система удаляет задачу "{task_id}"'))
def task_deleted(task_id: str) -> None:
    task = db.session.get(Task, int(clean(task_id)))
    assert task is None, f"Задача '{clean(task_id)}' должна быть удалена."


scenarios("../../docs/bdd/tasks_management.feature")
