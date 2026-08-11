import pytest

from app.redmine.client import (
    RedmineIssueResult,
    RedmineTimeEntryResult,
    RedmineVerifyResult,
    clear_activities_hook,
    clear_activities_request_log,
    clear_issue_hook,
    clear_time_entry_delete_hook,
    clear_time_entry_delete_request_log,
    clear_time_entry_hook,
    clear_time_entry_request_log,
    clear_verify_hook,
    normalize_base_url,
    set_activities_hook,
    set_issue_hook,
    set_time_entry_delete_hook,
    set_time_entry_hook,
    set_verify_hook,
)

from tests.bdd.driver import AppDriver, BddContext


@pytest.fixture()
def test_context() -> BddContext:
    return BddContext()


@pytest.fixture()
def api_client(client, test_context) -> AppDriver:
    return AppDriver(client=client, context=test_context)


@pytest.fixture(autouse=True)
def redmine_verify_mock(test_context: BddContext) -> None:
    def hook(api_key: str, base_url: str) -> RedmineVerifyResult:
        mock = test_context.redmine_mock
        if mock is None:
            return RedmineVerifyResult(ok=True)

        mode = mock.get("mode")
        if mode == "success":
            return RedmineVerifyResult(ok=True)

        error = mock.get("error", "unknown")
        if error == "401":
            return RedmineVerifyResult(
                ok=False,
                error_target="redmine_api",
                error_code="unauthorized",
                message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
            )
        if error == "404":
            return RedmineVerifyResult(
                ok=False,
                error_target="redmine_base_url",
                error_code="not_found",
                message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
            )
        if error == "network":
            return RedmineVerifyResult(
                ok=False,
                error_target="redmine_base_url",
                error_code="network",
                message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
            )
        if error == "ssl":
            return RedmineVerifyResult(
                ok=False,
                error_target="redmine_base_url",
                error_code="ssl",
                message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
            )
        if error == "timeout":
            return RedmineVerifyResult(
                ok=False,
                error_target="redmine_base_url",
                error_code="timeout",
                message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
            )
        return RedmineVerifyResult(
            ok=False,
            error_target="redmine_base_url",
            error_code="unknown",
            message="Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле.",
        )

    set_verify_hook(hook)
    yield
    clear_verify_hook()


@pytest.fixture(autouse=True)
def redmine_activities_mock(test_context: BddContext) -> None:
    clear_activities_request_log()

    def hook(api_key: str, base_url: str) -> tuple[list[dict], str | None]:
        normalized_base_url = normalize_base_url(base_url)
        mock = test_context.redmine_activities_mocks.get(normalized_base_url)
        if mock is None:
            return [], None

        mode = mock.get("mode")
        if mode == "success":
            return mock.get("activities", []), None
        if mode == "error":
            return [], mock.get("error", "unknown")
        return [], None

    set_activities_hook(hook)
    yield
    clear_activities_hook()
    clear_activities_request_log()


@pytest.fixture(autouse=True)
def redmine_issue_mock(test_context: BddContext) -> None:
    def hook(api_key: str, base_url: str, issue_id: int) -> RedmineIssueResult:
        mock = test_context.redmine_issue_mocks.get(issue_id)
        if mock is None:
            return RedmineIssueResult(
                ok=False,
                error_code="unknown",
                message="не удалось получить задачу",
            )

        mode = mock.get("mode")
        if mode == "success":
            return RedmineIssueResult(ok=True, title=mock.get("title", ""))
        if mode == "error":
            error = mock.get("error", "unknown")
            if error == "not_found":
                return RedmineIssueResult(
                    ok=False,
                    error_code="not_found",
                    message="задача не найдена",
                )
            if error == "connection":
                return RedmineIssueResult(
                    ok=False,
                    error_code="connection",
                    message="сбой связи",
                )
            return RedmineIssueResult(
                ok=False,
                error_code="unknown",
                message="не удалось получить задачу",
            )
        return RedmineIssueResult(
            ok=False,
            error_code="unknown",
            message="не удалось получить задачу",
        )

    set_issue_hook(hook)
    yield
    clear_issue_hook()


@pytest.fixture(autouse=True)
def redmine_time_entry_mock(test_context: BddContext) -> None:
    clear_time_entry_request_log()
    clear_time_entry_delete_request_log()
    if not hasattr(test_context, "redmine_time_entry_mocks"):
        test_context.redmine_time_entry_mocks = {}
    if not hasattr(test_context, "redmine_time_entry_delete_mocks"):
        test_context.redmine_time_entry_delete_mocks = {}

    def create_hook(api_key: str, base_url: str, payload: dict) -> RedmineTimeEntryResult:
        mocks = test_context.redmine_time_entry_mocks or {}
        issue_id = payload.get("issue_id")
        mock = mocks.get(f"issue:{issue_id}")
        if mock is None:
            row_id = (getattr(test_context, "time_entry_issue_to_row", {}) or {}).get(issue_id)
            if row_id is not None:
                mock = mocks.get(f"row:{row_id}")
        if mock is None:
            mock = mocks.get("default")
        if mock is None:
            return RedmineTimeEntryResult(ok=True, time_entry_id=900001)

        mode = mock.get("mode", "success")
        if mode == "success":
            return RedmineTimeEntryResult(
                ok=True,
                time_entry_id=int(mock.get("time_entry_id", 900001)),
            )
        error = mock.get("error", "unknown")
        if error == "connection":
            return RedmineTimeEntryResult(
                ok=False,
                error_code="connection",
                message="сбой связи",
            )
        return RedmineTimeEntryResult(
            ok=False,
            error_code=error,
            message=mock.get("message", "не удалось создать трудозатраты"),
        )

    def delete_hook(api_key: str, base_url: str, time_entry_id: int) -> RedmineTimeEntryResult:
        mocks = test_context.redmine_time_entry_delete_mocks or {}
        mock = mocks.get(int(time_entry_id)) or mocks.get("default")
        if mock is None:
            return RedmineTimeEntryResult(ok=True, time_entry_id=int(time_entry_id))
        mode = mock.get("mode", "success")
        if mode == "success":
            return RedmineTimeEntryResult(ok=True, time_entry_id=int(time_entry_id))
        error = mock.get("error", "unknown")
        if error == "connection":
            return RedmineTimeEntryResult(
                ok=False,
                error_code="connection",
                message="сбой связи",
                time_entry_id=int(time_entry_id),
            )
        return RedmineTimeEntryResult(
            ok=False,
            error_code=error,
            message=mock.get("message", "не удалось удалить трудозатраты"),
            time_entry_id=int(time_entry_id),
        )

    set_time_entry_hook(create_hook)
    set_time_entry_delete_hook(delete_hook)
    yield
    clear_time_entry_hook()
    clear_time_entry_delete_hook()
    clear_time_entry_request_log()
    clear_time_entry_delete_request_log()
