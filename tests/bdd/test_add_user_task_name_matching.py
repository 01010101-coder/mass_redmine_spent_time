pytest_plugins = [
    "tests.bdd.shared_steps",
    "tests.bdd.steps.time_tracking_mapping_page_steps",
    "tests.bdd.steps.time_tracking_mapping_page_mapping_tasks_steps",
]

from pytest_bdd import given, parsers, scenarios, then, when

from app.extensions import db
from app.models import Task, User
from tests.bdd.bdd_utils import clean
from tests.bdd.driver import AppDriver, BddContext
from tests.bdd.steps.time_tracking_mapping_page_mapping_tasks_steps import (  # noqa: F401
    auto_mapped_row,
    match_source_saved,
    process_created_with_status,
    search_task_in_row,
    system_creates_process,
    task_alias_exists_stage2,
    user_prepares_excel_upload,
    user_processes_exist,
    user_task_exists_stage2,
    user_tasks_exist_stage2,
)


@given(parsers.parse('Redmine по номеру задачи "{issue_id}" возвращает название "{title}"'))
def redmine_issue_success_for_matching(
    test_context: BddContext,
    issue_id: str,
    title: str,
) -> None:
    test_context.redmine_issue_mocks[int(clean(issue_id))] = {
        "mode": "success",
        "title": clean(title),
    }


@when(
    parsers.parse(
        'пользователь "{login}" создает задачу со значением "Название задачи" равным "{title}"'
    )
)
def create_task_with_duplicate_title(
    api_client: AppDriver,
    test_context: BddContext,
    login: str,
    title: str,
) -> None:
    test_context.redmine_issue_mocks[411] = {
        "mode": "success",
        "title": "Новая Redmine задача",
    }
    api_client.create_task_with_user_title(
        clean(login),
        clean(title),
        redmine_issue_id="411",
        redmine_issue_title="Новая Redmine задача",
    )


@then(
    parsers.parse(
        'система показывает задачу "{task_id}" с основным названием "{title}"'
    )
)
def task_primary_title_visible(
    test_context: BddContext,
    task_id: str,
    title: str,
) -> None:
    expected_task_id = clean(task_id)
    expected_title = clean(title)
    assert f'data-task-id="{expected_task_id}"' in test_context.message, (
        f"Ожидалась задача '{expected_task_id}'."
    )
    assert f'data-task-title="{expected_title}"' in test_context.message, (
        f"Ожидалось основное название '{expected_title}'."
    )


@then(
    parsers.parse(
        'система показывает для задачи "{task_id}" справочное название Redmine "{title}"'
    )
)
def task_redmine_reference_visible(
    test_context: BddContext,
    task_id: str,
    title: str,
) -> None:
    expected_task_id = clean(task_id)
    expected_title = clean(title)
    marker = f'data-task-id="{expected_task_id}"'
    index = test_context.message.find(marker)
    assert index != -1, f"Ожидалась задача '{expected_task_id}'."
    snippet = test_context.message[index: index + 600]
    assert expected_title in snippet, (
        f"Ожидалось справочное название Redmine '{expected_title}'."
    )


@then(
    parsers.parse(
        'система показывает ошибку поля "Название задачи" с текстом "{expected_message}"'
    )
)
def title_field_error_visible(
    test_context: BddContext,
    expected_message: str,
) -> None:
    expected = clean(expected_message)
    assert f'data-field-error="title"' in test_context.message, (
        "Ожидалась ошибка поля 'title'."
    )
    assert expected in test_context.message, (
        f"Ожидалось сообщение ошибки '{expected}'."
    )


@then(
    parsers.parse(
        'система не сопоставляет строку "{name}" ни с одной задачей'
    )
)
def row_not_mapped(test_context: BddContext, name: str) -> None:
    from app.models import TimeTrackingProcess

    process_id = test_context.last_created_process_id
    assert process_id is not None, "Ожидался созданный процесс."
    process = db.session.get(TimeTrackingProcess, process_id)
    assert process is not None, "Процесс не найден."
    row = next((item for item in process.rows if item.name == clean(name)), None)
    assert row is not None, f"Строка '{name}' не найдена."
    assert row.task_id is None, (
        f"Строка '{name}' не должна быть сопоставлена, получена задача '{row.task_id}'."
    )


@then(
    parsers.parse(
        'система показывает в выдаче отдельный вариант "{label}"'
    )
)
def search_result_variant_visible(test_context: BddContext, label: str) -> None:
    expected = clean(label)
    labels = [item.get("label", "") for item in test_context.task_search_results or []]
    assert expected in labels, (
        f"Ожидался вариант '{expected}' в выдаче, получено {labels}."
    )


@then(
    parsers.parse(
        'система выбирает задачу "{task_id}" при выборе названия "{title}"'
    )
)
def task_selected_by_title(
    api_client: AppDriver,
    test_context: BddContext,
    task_id: str,
    title: str,
) -> None:
    expected_task_id = int(clean(task_id))
    expected_title = clean(title)
    matched = next(
        (
            item
            for item in test_context.task_search_results or []
            if item.get("title") == expected_title
        ),
        None,
    )
    assert matched is not None, (
        f"Ожидался результат поиска с названием '{expected_title}'."
    )
    assert matched.get("id") == expected_task_id, (
        f"Ожидалась задача '{expected_task_id}', получено '{matched.get('id')}'."
    )
    row_id = getattr(test_context, "last_search_row_id", None)
    process_id = getattr(test_context, "last_search_process_id", None)
    assert row_id and process_id, "Не сохранён контекст последнего поиска."
    api_client.assign_task_to_process_row(
        test_context.auth_login or "",
        process_id,
        row_id,
        str(expected_task_id),
    )
    assert test_context.last_assigned_task_id == expected_task_id, (
        f"Ожидалось назначение задачи '{expected_task_id}'."
    )


@then(
    parsers.parse(
        'система не увеличивает количество задач пользователя "{login}"'
    )
)
def duplicate_task_not_created(login: str) -> None:
    user = User.query.filter_by(login=clean(login)).first()
    assert user is not None, f"Пользователь '{clean(login)}' должен существовать."
    count = Task.query.filter_by(user_id=user.id).count()
    assert count == 1, (
        f"Ожидалась одна задача пользователя, получено {count}."
    )


scenarios("../../docs/bdd/add-user-task-name-matching.feature")
