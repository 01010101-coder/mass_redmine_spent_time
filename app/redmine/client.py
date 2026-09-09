import json
import os
import socket
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable, Optional


REDMINE_CONNECTION_ERROR_MESSAGE = (
    "Не удалось проверить подключение к Redmine. Проверьте API ключ и Base URL в профиле."
)

_verify_hook: Optional[Callable[[str, str], "RedmineVerifyResult"]] = None
_activities_hook: Optional[
    Callable[[str, str], tuple[list[dict], Optional[str]]]
] = None
_issue_hook: Optional[Callable[[str, str, int], "RedmineIssueResult"]] = None
_time_entry_hook: Optional[
    Callable[[str, str, dict], "RedmineTimeEntryResult"]
] = None
_time_entry_delete_hook: Optional[
    Callable[[str, str, int], "RedmineTimeEntryResult"]
] = None
_activities_request_log: list[str] = []
_time_entry_request_log: list[dict] = []
_time_entry_delete_request_log: list[dict] = []


@dataclass
class RedmineTimeEntryResult:
    ok: bool
    time_entry_id: Optional[int] = None
    error_code: Optional[str] = None
    message: Optional[str] = None


@dataclass
class RedmineIssueResult:
    ok: bool
    title: Optional[str] = None
    error_code: Optional[str] = None
    message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "title": self.title,
            "error_code": self.error_code,
            "message": self.message,
        }


@dataclass
class RedmineVerifyResult:
    ok: bool
    error_target: Optional[str] = None
    error_code: Optional[str] = None
    message: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "error_target": self.error_target,
            "error_code": self.error_code,
            "message": self.message,
        }


def set_verify_hook(
    hook: Optional[Callable[[str, str], RedmineVerifyResult]],
) -> None:
  # AICODE-NOTE: Хук используется в BDD-тестах для имитации ответов Redmine API.
    global _verify_hook
    _verify_hook = hook


def clear_verify_hook() -> None:
    set_verify_hook(None)


def set_activities_hook(
    hook: Optional[Callable[[str, str], tuple[list[dict], Optional[str]]]],
) -> None:
    global _activities_hook
    _activities_hook = hook


def clear_activities_hook() -> None:
    set_activities_hook(None)


def set_issue_hook(
    hook: Optional[Callable[[str, str, int], RedmineIssueResult]],
) -> None:
    # AICODE-NOTE: Хук используется в BDD-тестах для имитации ответов Redmine issue API.
    global _issue_hook
    _issue_hook = hook


def clear_issue_hook() -> None:
    set_issue_hook(None)


def set_time_entry_hook(
    hook: Optional[Callable[[str, str, dict], "RedmineTimeEntryResult"]],
) -> None:
    # AICODE-NOTE: Хук используется в BDD-тестах для имитации создания time entry.
    global _time_entry_hook
    _time_entry_hook = hook


def clear_time_entry_hook() -> None:
    set_time_entry_hook(None)


def set_time_entry_delete_hook(
    hook: Optional[Callable[[str, str, int], "RedmineTimeEntryResult"]],
) -> None:
    # AICODE-NOTE: Хук используется в BDD-тестах для имитации удаления time entry.
    global _time_entry_delete_hook
    _time_entry_delete_hook = hook


def clear_time_entry_delete_hook() -> None:
    set_time_entry_delete_hook(None)


def clear_activities_request_log() -> None:
    global _activities_request_log
    _activities_request_log = []


def get_activities_request_log() -> list[str]:
    return list(_activities_request_log)


def clear_time_entry_request_log() -> None:
    global _time_entry_request_log
    _time_entry_request_log = []


def get_time_entry_request_log() -> list[dict]:
    return list(_time_entry_request_log)


def clear_time_entry_delete_request_log() -> None:
    global _time_entry_delete_request_log
    _time_entry_delete_request_log = []


def get_time_entry_delete_request_log() -> list[dict]:
    return list(_time_entry_delete_request_log)


def normalize_base_url(base_url: str) -> str:
    return base_url.strip().rstrip("/")


def _truthy_env(name: str) -> bool:
    value = (os.getenv(name) or "").strip().lower()
    return value in {"1", "true", "yes", "on"}


def _build_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()

    ca_bundle = (os.getenv("REDMINE_CA_BUNDLE") or "").strip()
    if ca_bundle:
        context.load_verify_locations(cafile=ca_bundle)

    # AICODE-NOTE: Временный аварийный режим для проблемных SSL-окружений; не использовать на prod постоянно.
    if _truthy_env("REDMINE_SSL_NO_VERIFY"):
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE

    return context


def _error_result(
    *,
    error_target: str,
    error_code: str,
) -> RedmineVerifyResult:
    return RedmineVerifyResult(
        ok=False,
        error_target=error_target,
        error_code=error_code,
        message=REDMINE_CONNECTION_ERROR_MESSAGE,
    )


def _probe_redmine_get(api_key: str, request_url: str, timeout: int) -> tuple[bool, Optional[str]]:
    request = urllib.request.Request(
        request_url,
        headers={
            "X-Redmine-API-Key": api_key,
            "Content-Type": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(
            request,
            timeout=timeout,
            context=_build_ssl_context(),
        ) as response:
            if response.status == 200:
                return True, None
            return False, "unknown"
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return False, "unauthorized"
        if exc.code == 404:
            return False, "not_found"
        return False, "unknown"
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, ssl.SSLError):
            return False, "ssl"
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return False, "timeout"
        return False, "network"
    except TimeoutError:
        return False, "timeout"


def fetch_time_entry_activities(api_key: str, base_url: str) -> tuple[list[dict], Optional[str]]:
    global _activities_request_log
    _activities_request_log.append("GET /enumerations/time_entry_activities.json")

    if _activities_hook is not None:
        return _activities_hook(api_key, base_url)

    normalized_base_url = normalize_base_url(base_url)
    request_url = f"{normalized_base_url}/enumerations/time_entry_activities.json"
    request = urllib.request.Request(
        request_url,
        headers={
            "X-Redmine-API-Key": api_key,
            "Content-Type": "application/json",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=10,
            context=_build_ssl_context(),
        ) as response:
            if response.status != 200:
                return [], "unknown"
            payload = json.loads(response.read().decode("utf-8"))
            raw_items = payload.get("time_entry_activities", [])
            activities = [
                {"redmine_id": int(item["id"]), "name": str(item["name"])}
                for item in raw_items
            ]
            return activities, None
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return [], "unauthorized"
        return [], "unknown"
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, ssl.SSLError):
            return [], "ssl"
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return [], "timeout"
        return [], "network"
    except TimeoutError:
        return [], "timeout"


def verify_current_user(api_key: str, base_url: str) -> RedmineVerifyResult:
    if _verify_hook is not None:
        return _verify_hook(api_key, base_url)

    normalized_base_url = normalize_base_url(base_url)
    # AICODE-NOTE: Сначала пингуем users/current.json, затем fallback на issues.json,
    # чтобы снизить ложные ошибки в окружениях с нестандартными ACL/прокси.
    primary_ok, primary_error = _probe_redmine_get(
        api_key,
        f"{normalized_base_url}/users/current.json",
        5,
    )
    if primary_ok:
        return RedmineVerifyResult(ok=True)
    if primary_error == "unauthorized":
        return _error_result(error_target="redmine_api", error_code="unauthorized")

    fallback_ok, fallback_error = _probe_redmine_get(
        api_key,
        f"{normalized_base_url}/issues.json?limit=1",
        5,
    )
    if fallback_ok:
        return RedmineVerifyResult(ok=True)
    if fallback_error == "unauthorized":
        return _error_result(error_target="redmine_api", error_code="unauthorized")

    if primary_error == "not_found":
        return _error_result(error_target="redmine_base_url", error_code="not_found")
    if primary_error == "ssl":
        return _error_result(error_target="redmine_base_url", error_code="ssl")
    if primary_error == "timeout":
        return _error_result(error_target="redmine_base_url", error_code="timeout")
    if primary_error == "network":
        return _error_result(error_target="redmine_base_url", error_code="network")
    return _error_result(error_target="redmine_base_url", error_code="unknown")


def _issue_error_result(error_code: str, message: str) -> RedmineIssueResult:
    return RedmineIssueResult(ok=False, error_code=error_code, message=message)


def fetch_issue(api_key: str, base_url: str, issue_id: int) -> RedmineIssueResult:
    if _issue_hook is not None:
        return _issue_hook(api_key, base_url, issue_id)

    normalized_base_url = normalize_base_url(base_url)
    request_url = f"{normalized_base_url}/issues/{issue_id}.json"
    request = urllib.request.Request(
        request_url,
        headers={
            "X-Redmine-API-Key": api_key,
            "Content-Type": "application/json",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=5,
            context=_build_ssl_context(),
        ) as response:
            if response.status != 200:
                return _issue_error_result("unknown", "не удалось получить задачу")
            payload = json.loads(response.read().decode("utf-8"))
            issue = payload.get("issue", {})
            title = issue.get("subject")
            if not title:
                return _issue_error_result("unknown", "не удалось получить задачу")
            return RedmineIssueResult(ok=True, title=str(title))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return _issue_error_result("not_found", "задача не найдена")
        return _issue_error_result("unknown", "не удалось получить задачу")
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (TimeoutError, socket.timeout)):
            return _issue_error_result("connection", "сбой связи")
        return _issue_error_result("connection", "сбой связи")
    except TimeoutError:
        return _issue_error_result("connection", "сбой связи")


def create_time_entry(
    *,
    api_key: str,
    base_url: str,
    issue_id: int,
    hours: float,
    spent_on: str,
    activity_id: int | None = None,
    comments: str | None = None,
) -> RedmineTimeEntryResult:
    global _time_entry_request_log

    payload = {
        "issue_id": issue_id,
        "hours": hours,
        "spent_on": spent_on,
        "activity_id": activity_id,
        "comments": comments,
    }
    _time_entry_request_log.append(dict(payload))

    if _time_entry_hook is not None:
        return _time_entry_hook(api_key, base_url, payload)

    # AICODE-NOTE: Для создания трудозатрат используется только последовательная отправка без batch.
    body = {
        "time_entry": {
            "issue_id": issue_id,
            "hours": hours,
            "spent_on": spent_on,
        }
    }
    if activity_id is not None:
        body["time_entry"]["activity_id"] = activity_id
    if comments:
        body["time_entry"]["comments"] = comments

    normalized_base_url = normalize_base_url(base_url)
    request_url = f"{normalized_base_url}/time_entries.json"
    request = urllib.request.Request(
        request_url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "X-Redmine-API-Key": api_key,
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=10,
            context=_build_ssl_context(),
        ) as response:
            if response.status not in {200, 201}:
                return RedmineTimeEntryResult(
                    ok=False,
                    error_code="unknown",
                    message="не удалось создать трудозатраты",
                )
            response_payload = json.loads(response.read().decode("utf-8"))
            time_entry = response_payload.get("time_entry", {})
            entry_id = time_entry.get("id")
            return RedmineTimeEntryResult(
                ok=True,
                time_entry_id=int(entry_id) if entry_id is not None else None,
            )
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            return RedmineTimeEntryResult(
                ok=False,
                error_code="unauthorized",
                message="ошибка авторизации Redmine",
            )
        if exc.code == 422:
            return RedmineTimeEntryResult(
                ok=False,
                error_code="validation",
                message="данные трудозатрат отклонены Redmine",
            )
        return RedmineTimeEntryResult(
            ok=False,
            error_code="unknown",
            message="не удалось создать трудозатраты",
        )
    except urllib.error.URLError:
        return RedmineTimeEntryResult(
            ok=False,
            error_code="connection",
            message="сбой связи",
        )
    except TimeoutError:
        return RedmineTimeEntryResult(
            ok=False,
            error_code="connection",
            message="сбой связи",
        )


def delete_time_entry(
    *,
    api_key: str,
    base_url: str,
    time_entry_id: int,
) -> RedmineTimeEntryResult:
    global _time_entry_delete_request_log

    payload = {"time_entry_id": int(time_entry_id)}
    _time_entry_delete_request_log.append(dict(payload))

    if _time_entry_delete_hook is not None:
        return _time_entry_delete_hook(api_key, base_url, int(time_entry_id))

    # AICODE-NOTE: Откат удаляет ранее созданные time entries по сохранённым id.
    normalized_base_url = normalize_base_url(base_url)
    request_url = f"{normalized_base_url}/time_entries/{int(time_entry_id)}.json"
    request = urllib.request.Request(
        request_url,
        headers={
            "X-Redmine-API-Key": api_key,
            "Content-Type": "application/json",
        },
        method="DELETE",
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=10,
            context=_build_ssl_context(),
        ) as response:
            if response.status not in {200, 204}:
                return RedmineTimeEntryResult(
                    ok=False,
                    error_code="unknown",
                    message="не удалось удалить трудозатраты",
                    time_entry_id=int(time_entry_id),
                )
            return RedmineTimeEntryResult(ok=True, time_entry_id=int(time_entry_id))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            # Уже отсутствует в Redmine — считаем откат успешным для этой записи.
            return RedmineTimeEntryResult(ok=True, time_entry_id=int(time_entry_id))
        if exc.code == 401:
            return RedmineTimeEntryResult(
                ok=False,
                error_code="unauthorized",
                message="ошибка авторизации Redmine",
                time_entry_id=int(time_entry_id),
            )
        return RedmineTimeEntryResult(
            ok=False,
            error_code="unknown",
            message="не удалось удалить трудозатраты",
            time_entry_id=int(time_entry_id),
        )
    except urllib.error.URLError:
        return RedmineTimeEntryResult(
            ok=False,
            error_code="connection",
            message="сбой связи",
            time_entry_id=int(time_entry_id),
        )
    except TimeoutError:
        return RedmineTimeEntryResult(
            ok=False,
            error_code="connection",
            message="сбой связи",
            time_entry_id=int(time_entry_id),
        )
