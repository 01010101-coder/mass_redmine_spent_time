import re
from io import BytesIO
from typing import Any, Dict, Optional

from flask import Response

from app.extensions import db
from app.models import User

from tests.bdd.bdd_utils import clean, normalize_cell


class BddContext:
    def __init__(self) -> None:
        self.response = None  # type: Optional[Response]
        self.message = ""
        self.redirect_location = ""
        self.auth_login = None  # type: Optional[str]
        self.password_by_login = {}  # type: Dict[str, str]
        self.profile_initial_state = {}  # type: Dict[str, str]
        self.profile_current_state = {}  # type: Dict[str, str]
        self.redmine_api_encrypted_by_login = {}  # type: Dict[str, str]
        self.redmine_base_url_by_login = {}  # type: Dict[str, str]
        self.redmine_mock = None  # type: Optional[Dict[str, str]]
        self.redmine_validation_started = False
        self.redmine_validation_completed = False
        self.redmine_validation_response = None  # type: Optional[Dict[str, Any]]
        self.profile_html_before_validation = ""
        self.redmine_activities_mocks = {}  # type: Dict[str, Dict[str, Any]]
        self.redmine_issue_mocks = {}  # type: Dict[int, Dict[str, Any]]
        self.task_form_state = {}  # type: Dict[str, Any]
        self.upload_files = {}  # type: Dict[str, bytes]
        self.import_rows_by_login = {}  # type: Dict[str, list]
        self.last_process_mapping_url = None  # type: Optional[str]
        self.redmine_time_entry_mocks = {}  # type: Dict[str, Dict[str, Any]]
        self.time_entry_issue_to_row = {}  # type: Dict[int, int]
        self.task_search_results = []  # type: list
        self.last_created_process_id = None  # type: Optional[int]
        self.last_assigned_task_id = None  # type: Optional[int]
        self.access_result = None  # type: Optional[str]


class AppDriver:
    def __init__(self, client: Any, context: BddContext):
        self.client = client
        self.context = context

    def create_user(
        self,
        login: str,
        role: str,
        must_change_password: bool,
        is_active: bool,
        password: str = "TempPass123",
    ) -> User:
        user = User(
            login=login,
            role=role,
            must_change_password=must_change_password,
            is_active=is_active,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        self.context.password_by_login[login] = password
        return user

    def set_password(self, login: str, password: str) -> None:
        user = User.query.filter_by(login=login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден при установке пароля.")
        user.set_password(password)
        db.session.commit()
        self.context.password_by_login[login] = password

    def login(self, login: str, password: str) -> None:
        response = self.client.post(
            "/auth/login",
            data={"login": login, "password": password},
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        if self.session_user_login() == login:
            self.context.auth_login = login

    def force_auth_as(self, login: str) -> None:
        user = User.query.filter_by(login=login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден для аутентификации.")
        with self.client.session_transaction() as session:
            session["_user_id"] = str(user.id)
            session["_fresh"] = True
        self.context.auth_login = login

    def set_session_state(self, login: str, state: str) -> None:
        normalized_state = normalize_cell(state)
        if normalized_state == "authenticated":
            self.force_auth_as(login)
            return
        if normalized_state == "not_authenticated":
            with self.client.session_transaction() as session:
                session.clear()
            self.context.auth_login = None
            return
        raise AssertionError(f"Неизвестное состояние сессии '{state}'.")

    def change_password(self, login: str, current_password: str, new_password: str) -> None:
        self.force_auth_as(login)
        response = self.client.post(
            "/auth/change-password",
            data={
                "current_password": current_password,
                "new_password": new_password,
                "confirm_password": new_password,
            },
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        if response.status_code in {301, 302, 303, 307, 308}:
            self.context.password_by_login[login] = new_password

    def submit_change_password_form(self, login: str, new_password: str, confirm_password: str) -> None:
        self.force_auth_as(login)
        current_password = self.context.password_by_login.get(login, "TempPass123")
        response = self.client.post(
            "/auth/change-password",
            data={
                "current_password": current_password,
                "new_password": new_password,
                "confirm_password": confirm_password,
            },
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)
        if response.status_code == 200 and "Пароль успешно изменен" in self.context.message:
            self.context.password_by_login[login] = new_password

    def create_user_from_admin(self, login: str, temporary_password: str, role: str) -> None:
        response = self.client.post(
            "/admin/users/create",
            data={
                "login": login,
                "temporary_password": temporary_password,
                "role": role,
            },
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)
        if response.status_code == 200 and "Логин уже занят" not in self.context.message:
            self.context.password_by_login[login] = temporary_password

    def fetch_admin_users(self) -> None:
        response = self.client.get("/admin/users", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def reset_user_password(self, target_login: str, new_password: str) -> None:
        user = User.query.filter_by(login=target_login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{target_login}' не найден для сброса пароля.")
        response = self.client.post(
            f"/admin/users/{user.id}/reset-password",
            data={"new_password": new_password},
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)
        if response.status_code == 200 and "Минимальная длина пароля составляет 8" not in self.context.message:
            self.context.password_by_login[target_login] = new_password

    def fetch_user_detail(self, login: str) -> None:
        user = User.query.filter_by(login=login).first()
        if user is None:
            response = self.client.get("/admin/users/999999", follow_redirects=False)
        else:
            response = self.client.get(f"/admin/users/{user.id}", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def session_user_login(self) -> Optional[str]:
        with self.client.session_transaction() as session:
            user_id = session.get("_user_id")
        if not user_id:
            return None
        user = db.session.get(User, int(user_id))
        return user.login if user else None

    def set_redmine_api_key(self, login: str, api_key: str) -> None:
        user = User.query.filter_by(login=login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден при установке redmine api ключа.")
        user.set_redmine_api_key(api_key)
        db.session.commit()
        self.context.redmine_api_encrypted_by_login[login] = user.redmine_api_encrypted or ""

    def set_redmine_base_url(self, login: str, base_url: str) -> None:
        user = User.query.filter_by(login=login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден при установке base url.")
        user.redmine_base_url = normalize_cell(base_url) or None
        db.session.commit()
        self.context.redmine_base_url_by_login[login] = user.redmine_base_url or ""

    def _profile_field_key(self, field_name: str) -> str:
        normalized = normalize_cell(field_name)
        mapping = {
            "login": "login",
            "password_old": "password_old",
            "password_new": "password_new",
            "redmine-api": "redmine_api",
            "base-url": "base_url",
        }
        if normalized not in mapping:
            raise AssertionError(f"Неизвестное поле профиля '{field_name}'.")
        return mapping[normalized]

    def _capture_profile_state(self, login: str) -> Dict[str, str]:
        user = User.query.filter_by(login=login).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден для профиля.")
        return {
            "login": user.login,
            "password_old": "",
            "password_new": "",
            "redmine_api": "",
            "base_url": user.redmine_base_url or "",
        }

    def open_main(self, login: str) -> None:
        self.force_auth_as(login)
        response = self.client.get("/", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def open_profile(self, login: str) -> None:
        response = self.client.get("/profile/", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        if response.status_code == 200:
            initial_state = self._capture_profile_state(login)
            self.context.profile_initial_state = dict(initial_state)
            self.context.profile_current_state = dict(initial_state)

    def open_profile_for_user(self, actor_login: str, target_login: str) -> None:
        self.force_auth_as(actor_login)
        response = self.client.get(f"/profile/{normalize_cell(target_login)}", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def change_profile_field(self, login: str, field_name: str, new_value: str) -> None:
        if not self.context.profile_current_state:
            self.context.profile_current_state = self._capture_profile_state(login)
            self.context.profile_initial_state = dict(self.context.profile_current_state)
        field_key = self._profile_field_key(field_name)
        self.context.profile_current_state[field_key] = normalize_cell(new_value)

    def submit_profile_form(self, login: str, row: Dict[str, str]) -> None:
        self.force_auth_as(login)
        self.context.redmine_validation_started = False
        self.context.redmine_validation_completed = False
        self.context.redmine_validation_response = None
        self.context.profile_html_before_validation = ""

        response = self.client.post(
            "/profile/",
            data={
                "login": clean(row["login"]),
                "password_old": clean(row.get("password_old", "")),
                "password_new": clean(row.get("password_new", "")),
                "redmine_api": clean(row.get("redmine-api", "")),
                "redmine_base_url": clean(row.get("base-url", "")),
            },
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)

        if (
            response.status_code == 200
            and "Данные профиля успешно сохранены" in self.context.message
        ):
            new_login = clean(row["login"])
            new_password = clean(row.get("password_new", ""))
            if new_password:
                self.context.password_by_login[new_login] = new_password
            if new_login != login and login in self.context.password_by_login:
                self.context.password_by_login[new_login] = self.context.password_by_login.pop(login)
            if login in self.context.redmine_api_encrypted_by_login:
                user = User.query.filter_by(login=new_login).first()
                if user is not None:
                    self.context.redmine_api_encrypted_by_login[new_login] = user.redmine_api_encrypted or ""
                    if new_login != login:
                        self.context.redmine_api_encrypted_by_login.pop(login, None)
            user_after_save = User.query.filter_by(login=new_login).first()
            if user_after_save is not None:
                self.context.redmine_base_url_by_login[new_login] = user_after_save.redmine_base_url or ""
                if new_login != login:
                    self.context.redmine_base_url_by_login.pop(login, None)

        if 'data-trigger-redmine-validation="true"' in self.context.message:
            self.context.redmine_validation_started = True
            self.context.profile_html_before_validation = self.context.message

    def run_redmine_validation(self) -> None:
        response = self.client.post("/profile/validate-redmine-connection")
        self.context.response = response
        self.context.redmine_validation_response = response.get_json()
        self.context.redmine_validation_completed = True

        profile_response = self.client.get("/profile/")
        if profile_response.status_code == 200:
            self.context.message = profile_response.get_data(as_text=True)

    def recheck_redmine_connection_from_main(self, login: str) -> None:
        self.force_auth_as(login)
        self.run_redmine_validation()

    def run_redmine_issue_lookup(self, login: str, issue_id: str) -> None:
        self.force_auth_as(login)
        response = self.client.get(
            f"/tasks/lookup-issue?redmine_issue_id={clean(issue_id)}",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        payload = response.get_json(silent=True)
        if payload is None:
            self.context.message = response.get_data(as_text=True)
            return
        self.context.message = str(payload)

    def open_directories(self, login: str) -> None:
        response = self.client.get("/directories/", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def open_activities_directory(self, login: str) -> None:
        response = self.client.get("/directories/activities", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def select_activity_default(self, login: str, redmine_id: str) -> None:
        self.force_auth_as(login)
        from app.models import Activity

        activity = Activity.query.filter_by(redmine_id=int(clean(redmine_id))).first()
        if activity is None:
            raise AssertionError(f"Activity с redmine id '{redmine_id}' не найдена.")
        response = self.client.post(
            f"/directories/activities/{activity.id}/set-default",
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)

    def save_activities_directory(self, login: str) -> None:
        self.force_auth_as(login)
        page_response = self.client.get("/directories/activities")
        html = page_response.get_data(as_text=True)
        checked_ids = re.findall(
            r'name="default_activity_id"[^>]*value="(\d+)"[^>]*checked',
            html,
        )
        response = self.client.post(
            "/directories/activities",
            data={"default_activity_id": checked_ids},
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.request.path if response.request else ""
        self.context.message = response.get_data(as_text=True)

    def open_tasks_page(self, login: str) -> None:
        response = self.client.get("/tasks/", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def open_task_create_form(self, login: str) -> None:
        self.force_auth_as(login)
        response = self.client.get("/tasks/new", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        self.context.task_form_state = {}

    def lookup_task_issue(self, issue_id: str) -> None:
        response = self.client.get(
            f"/tasks/lookup-issue?redmine_issue_id={clean(issue_id)}",
            follow_redirects=False,
        )
        self.context.response = response
        payload = response.get_json()
        if payload and payload.get("ok"):
            self.context.task_form_state["redmine_issue_id"] = clean(issue_id)
            self.context.task_form_state["redmine_issue_title"] = payload.get("title", "")
        else:
            self.context.task_form_state["redmine_issue_id"] = clean(issue_id)
            self.context.task_form_state["redmine_issue_title"] = ""

    def set_task_form_issue_number(self, issue_id: str) -> None:
        self.lookup_task_issue(issue_id)

    def change_task_form_issue_number(self, issue_id: str) -> None:
        self.context.task_form_state["redmine_issue_title"] = ""
        self.context.task_form_state["pending_issue_id"] = clean(issue_id)

    def fetch_pending_task_issue_title(self) -> None:
        issue_id = self.context.task_form_state.get("pending_issue_id")
        if not issue_id:
            return
        self.lookup_task_issue(issue_id)

    def _resolve_activity_id(self, login: str, activity_redmine_id: str) -> int:
        from app.models import Activity
        from app.redmine.client import normalize_base_url

        user = User.query.filter_by(login=login).first()
        assert user is not None, f"Пользователь '{login}' не найден."
        user_base_url = normalize_base_url(user.redmine_base_url or "")
        query = Activity.query.filter_by(redmine_id=int(clean(activity_redmine_id)))
        if user_base_url:
            query = query.filter_by(base_url=user_base_url)
        activity = query.first()
        assert activity is not None, (
            f"Activity с redmine id '{activity_redmine_id}' не найдена."
        )
        return activity.id

    def _resolve_activity_id_by_name(self, login: str, activity_name: str) -> int:
        from app.models import Activity
        from app.redmine.client import normalize_base_url

        user = User.query.filter_by(login=login).first()
        assert user is not None, f"Пользователь '{login}' не найден."
        user_base_url = normalize_base_url(user.redmine_base_url or "")
        query = Activity.query.filter_by(name=clean(activity_name))
        if user_base_url:
            query = query.filter_by(base_url=user_base_url)
        activity = query.first()
        if activity is None:
            activity = Activity(
                redmine_id=Activity.query.count() + 200,
                name=clean(activity_name),
                base_url=user_base_url or "https://redmine.test.local",
                is_active=True,
                is_default=False,
            )
            db.session.add(activity)
            db.session.commit()
        return activity.id

    def submit_task_create_form(self, login: str, row: Dict[str, str]) -> None:
        self.force_auth_as(login)
        issue_id = clean(row["redmine_issue_id"])
        activity_id = self._resolve_activity_id(login, row["activity_id"])
        issue_title = self.context.task_form_state.get("redmine_issue_title", "")
        if not issue_title:
            lookup_response = self.client.get(
                f"/tasks/lookup-issue?redmine_issue_id={issue_id}",
                follow_redirects=False,
            )
            payload = lookup_response.get_json() or {}
            if payload.get("ok"):
                issue_title = payload.get("title", "")

        title_value = clean(row.get("title", issue_title or "Задача"))
        response = self.client.post(
            "/tasks/",
            data={
                "title": title_value,
                "redmine_issue_id": issue_id,
                "redmine_issue_title": issue_title,
                "activity_id": str(activity_id),
                "comment": clean(row.get("comment", "")),
                "submit": "Сохранить",
            },
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        if response.status_code in {301, 302, 303, 307, 308}:
            follow_response = self.client.get(response.headers["Location"], follow_redirects=False)
            self.context.message = follow_response.get_data(as_text=True)
        else:
            self.context.message = response.get_data(as_text=True)

    def open_task_detail(self, login: str, task_id: str) -> None:
        self.force_auth_as(login)
        response = self.client.get(f"/tasks/{clean(task_id)}", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def update_task(self, login: str, task_id: str, row: Dict[str, str]) -> None:
        self.force_auth_as(login)
        issue_id = clean(row["redmine_issue_id"])
        if "activity_id" in row:
            activity_id = self._resolve_activity_id(login, row["activity_id"])
        else:
            activity_id = self._resolve_activity_id_by_name(login, row["activity_name"])

        lookup_response = self.client.get(
            f"/tasks/lookup-issue?redmine_issue_id={issue_id}",
            follow_redirects=False,
        )
        payload = lookup_response.get_json() or {}
        issue_title = payload.get("title", "") if payload.get("ok") else ""

        response = self.client.post(
            f"/tasks/{clean(task_id)}/edit",
            data={
                "title": clean(row.get("title", issue_title or "Задача")),
                "redmine_issue_id": issue_id,
                "redmine_issue_title": issue_title,
                "activity_id": str(activity_id),
                "comment": clean(row.get("comment", "")),
                "submit": "Сохранить",
            },
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def add_task_alias(self, login: str, task_id: str, alias: str) -> None:
        self.force_auth_as(login)
        response = self.client.post(
            f"/tasks/{clean(task_id)}/aliases",
            data={"alias": clean(alias)},
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def delete_task_alias(self, login: str, task_id: str, alias_id: str) -> None:
        self.force_auth_as(login)
        response = self.client.post(
            f"/tasks/{clean(task_id)}/aliases/{clean(alias_id)}/delete",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def archive_task(self, login: str, task_id: str) -> None:
        self.force_auth_as(login)
        response = self.client.post(
            f"/tasks/{clean(task_id)}/archive",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def delete_task(self, login: str, task_id: str) -> None:
        self.force_auth_as(login)
        response = self.client.post(
            f"/tasks/{clean(task_id)}/delete",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    # AICODE-NOTE: Формат сессии импорта совпадает с app.time_tracking.session_store.
    TIME_TRACKING_IMPORT_SESSION_KEY = "time_tracking_imports"

    def _time_tracking_page_path(self, page_name: str) -> str:
        mapping = {
            "Мапинга данных": "/time-tracking/mapping",
        }
        normalized_page = clean(page_name)
        page_path = mapping.get(normalized_page)
        if page_path is None:
            raise AssertionError(f"Неизвестная страница трекинга времени '{page_name}'.")
        return page_path

    def store_upload_file(self, file_name: str, content: bytes) -> None:
        self.context.upload_files[clean(file_name)] = content

    def store_import_rows(self, login: str, rows: list[Dict[str, str]]) -> None:
        self.context.import_rows_by_login[clean(login)] = rows

    def _format_import_rows_for_session(self, rows: list[Dict[str, str]]) -> list[Dict[str, str]]:
        formatted_rows = []
        for row in rows:
            formatted_rows.append(
                {
                    "row_number": clean(row["row_number"]),
                    "name": clean(row["name"]),
                    "work_date": clean(row["work_date"]),
                    "duration": clean(row["duration"]),
                }
            )
        return formatted_rows

    def _inject_import_rows_to_session(self, login: str) -> None:
        user = User.query.filter_by(login=clean(login)).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден для импорта.")
        rows = self.context.import_rows_by_login.get(clean(login), [])
        with self.client.session_transaction() as session:
            all_imports = dict(session.get(self.TIME_TRACKING_IMPORT_SESSION_KEY, {}))
            all_imports[str(user.id)] = {
                "rows": self._format_import_rows_for_session(rows),
                "skipped_count": 0,
            }
            session[self.TIME_TRACKING_IMPORT_SESSION_KEY] = all_imports

    def _collect_response_messages(self, response: Response, follow_location: bool = True) -> str:
        body = response.get_data(as_text=True)
        redirect_codes = {301, 302, 303, 307, 308}
        if follow_location and response.status_code in redirect_codes:
            location = response.headers.get("Location", "")
            if location:
                follow_response = self.client.get(location, follow_redirects=False)
                body += follow_response.get_data(as_text=True)

        with self.client.session_transaction() as session:
            flashes = session.get("_flashes", [])
            flash_text = "".join(message for _, message in flashes)

        return body + flash_text

    def upload_time_tracking_file(self, login: str, file_name: str) -> None:
        normalized_login = clean(login)
        normalized_file_name = clean(file_name)
        if self.context.auth_login == normalized_login:
            self.force_auth_as(normalized_login)

        file_content = self.context.upload_files.get(normalized_file_name)
        if file_content is None:
            raise AssertionError(f"Файл '{normalized_file_name}' не подготовлен в тестовом контексте.")

        extension = normalized_file_name.rsplit(".", 1)[-1].lower()
        mimetype = "application/octet-stream"
        if extension == "xlsx":
            mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif extension == "csv":
            mimetype = "text/csv"
        elif extension == "xls":
            mimetype = "application/vnd.ms-excel"

        response = self.client.post(
            "/time-tracking/upload",
            data={
                "file": (
                    BytesIO(file_content),
                    normalized_file_name,
                    mimetype,
                )
            },
            content_type="multipart/form-data",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = self._collect_response_messages(response)

    def open_time_tracking_mapping_page(self, login: str) -> None:
        normalized_login = clean(login)
        if self.context.auth_login == normalized_login:
            self.force_auth_as(normalized_login)
            self._inject_import_rows_to_session(normalized_login)
        response = self.client.get("/time-tracking/mapping", follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def create_time_tracking_process(
        self,
        login: str,
        process_id: str,
        status: str,
        started_at: str,
    ) -> None:
        from datetime import datetime

        from app.models import TimeTrackingProcess, User

        user = User.query.filter_by(login=clean(login)).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден.")
        started = datetime.fromisoformat(clean(started_at).replace("Z", "+00:00")).replace(
            tzinfo=None
        )
        process = TimeTrackingProcess(
            id=int(clean(process_id)),
            user_id=user.id,
            status=clean(status),
            started_at=started,
        )
        db.session.add(process)
        db.session.commit()

    def open_process_mapping_page(self, login: str, process_id: str) -> None:
        if self.context.auth_login == clean(login):
            self.force_auth_as(clean(login))
        response = self.client.get(
            f"/time-tracking/processes/{clean(process_id)}/mapping",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        self.context.last_process_mapping_url = (
            f"/time-tracking/processes/{clean(process_id)}/mapping"
        )
        if response.status_code == 200:
            self.context.access_result = "allowed"
        elif response.status_code in {301, 302, 303, 307, 308}:
            location = self.context.redirect_location or ""
            if "/auth/login" in location or location.endswith("/login"):
                self.context.access_result = "redirect_to_login"
            else:
                self.context.access_result = "redirect"
        else:
            self.context.access_result = f"status_{response.status_code}"

    def open_path(self, login: str, path: str) -> None:
        if self.context.auth_login == clean(login):
            self.force_auth_as(clean(login))
        response = self.client.get(clean(path), follow_redirects=False)
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def browser_back_to_process_mapping(self, login: str) -> None:
        url = getattr(self.context, "last_process_mapping_url", None)
        if not url:
            raise AssertionError("Не сохранён URL страницы мапинга для возврата назад.")
        self.open_path(login, url)

    def _ensure_placeholder_task(self, user_id: int, task_id: int) -> None:
        from decimal import Decimal

        from app.models import Activity, Task, User
        from app.redmine.client import normalize_base_url

        existing = db.session.get(Task, task_id)
        if existing is not None:
            return

        user = db.session.get(User, user_id)
        base_url = normalize_base_url(
            (user.redmine_base_url if user else None) or "https://redmine.test.local"
        )
        if user and not user.redmine_base_url:
            user.redmine_base_url = base_url
        activity = Activity.query.filter_by(base_url=base_url).first()
        if activity is None:
            activity = Activity(
                redmine_id=12,
                name="Разработка",
                base_url=base_url,
                is_active=True,
                is_default=True,
            )
            db.session.add(activity)
            db.session.flush()
        db.session.add(
            Task(
                id=task_id,
                user_id=user_id,
                redmine_issue_id=task_id,
                redmine_issue_title=f"Task {task_id}",
                title=f"Task {task_id}",
                activity_id=activity.id,
                hours=Decimal("1"),
            )
        )
        db.session.flush()

    def ensure_user_redmine_credentials(self, login: str) -> None:
        from app.models import User

        user = User.query.filter_by(login=clean(login)).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден.")
        if not user.redmine_base_url:
            user.redmine_base_url = "https://redmine.test.local"
        if not user.has_redmine_api_key:
            user.set_redmine_api_key("test-api-key")
        db.session.commit()

    def create_user_tasks(self, login: str, rows: list[dict]) -> None:
        from datetime import datetime
        from decimal import Decimal

        from app.models import Activity, Task, User
        from app.redmine.client import normalize_base_url

        user = User.query.filter_by(login=clean(login)).first()
        if user is None:
            raise AssertionError(f"Пользователь '{login}' не найден.")
        base_url = normalize_base_url(user.redmine_base_url or "https://redmine.test.local")
        if not user.redmine_base_url:
            user.redmine_base_url = base_url
        activity = Activity.query.filter_by(base_url=base_url, name="Разработка").first()
        if activity is None:
            activity = Activity(
                redmine_id=12,
                name="Разработка",
                base_url=base_url,
                is_active=True,
                is_default=True,
            )
            db.session.add(activity)
            db.session.flush()

        for row in rows:
            task_id = int(clean(row["task_id"]))
            task = db.session.get(Task, task_id)
            if task is None:
                task = Task(
                    id=task_id,
                    user_id=user.id,
                    title=clean(row.get("title", row["redmine_issue_title"])),
                    redmine_issue_id=int(clean(row["redmine_issue_id"])),
                    redmine_issue_title=clean(row["redmine_issue_title"]),
                    activity_id=activity.id,
                    hours=Decimal(clean(row.get("hours", "1"))),
                )
                db.session.add(task)
            else:
                task.title = clean(row.get("title", row["redmine_issue_title"]))
                task.redmine_issue_id = int(clean(row["redmine_issue_id"]))
                task.redmine_issue_title = clean(row["redmine_issue_title"])
            if "updated_at" in row and clean(row["updated_at"]):
                task.updated_at = datetime.fromisoformat(
                    clean(row["updated_at"]).replace("Z", "+00:00")
                ).replace(tzinfo=None)
            db.session.flush()
        db.session.commit()

    def add_task_alias_rows(self, task_id: str, rows: list[dict]) -> None:
        from app.models import TaskAlias

        for row in rows:
            kwargs = {
                "task_id": int(clean(task_id)),
                "alias": clean(row["alias"]),
            }
            if "alias_id" in row and clean(row["alias_id"]):
                kwargs["id"] = int(clean(row["alias_id"]))
            existing = TaskAlias.query.filter_by(
                task_id=kwargs["task_id"],
                alias=kwargs["alias"],
            ).first()
            if existing is None:
                db.session.add(TaskAlias(**kwargs))
        db.session.commit()

    def add_process_rows(self, process_id: str, rows: list[dict]) -> None:
        from app.models import Task, TimeTrackingProcess, TimeTrackingProcessRow

        process = db.session.get(TimeTrackingProcess, int(clean(process_id)))
        if process is None:
            raise AssertionError(f"Процесс '{process_id}' не найден.")

        for row in rows:
            task_id_raw = clean(row.get("task_id", ""))
            task_id = int(task_id_raw) if task_id_raw else None
            if task_id is not None:
                self._ensure_placeholder_task(process.user_id, task_id)

            posted_raw = clean(row.get("posted_to_redmine", "false"))
            posted = posted_raw.lower() in {"true", "1", "yes"}
            entry_raw = clean(row.get("redmine_time_entry_id", ""))
            error_raw = clean(row.get("post_error", ""))
            process_row = TimeTrackingProcessRow(
                id=int(clean(row["row_id"])),
                process_id=process.id,
                row_number=int(clean(row["row_number"])),
                name=clean(row["name"]),
                work_date=clean(row["work_date"]),
                duration=clean(row["duration"]),
                task_id=task_id,
                match_source=clean(row.get("match_source", "none")) or "none",
                posted_to_redmine=posted,
                redmine_time_entry_id=int(entry_raw) if entry_raw else None,
                post_error=error_raw or None,
            )
            db.session.add(process_row)
        db.session.commit()

        for row in rows:
            task_id_raw = clean(row.get("task_id", ""))
            if not task_id_raw:
                continue
            task = db.session.get(Task, int(task_id_raw))
            if task is not None:
                self.context.time_entry_issue_to_row[task.redmine_issue_id] = int(
                    clean(row["row_id"])
                )

    def search_tasks_for_process_row(
        self,
        login: str,
        query: str,
        row_id: str,
        process_id: str,
    ) -> None:
        self.force_auth_as(clean(login))
        response = self.client.get(
            f"/time-tracking/tasks/search?q={clean(query)}",
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)
        payload = response.get_json(silent=True) or {}
        self.context.task_search_results = payload.get("results", [])
        self.context.last_search_row_id = clean(row_id)
        self.context.last_search_process_id = clean(process_id)

    def create_task_with_user_title(
        self,
        login: str,
        title: str,
        *,
        redmine_issue_id: str = "411",
        redmine_issue_title: str = "Новая Redmine задача",
    ) -> None:
        self.force_auth_as(clean(login))
        activity_id = self._resolve_activity_id_by_name(clean(login), "Разработка")
        response = self.client.post(
            "/tasks/",
            data={
                "title": clean(title),
                "redmine_issue_id": clean(redmine_issue_id),
                "redmine_issue_title": clean(redmine_issue_title),
                "activity_id": str(activity_id),
                "comment": "",
                "submit": "Сохранить",
            },
            follow_redirects=False,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        if response.status_code in {301, 302, 303, 307, 308}:
            follow_response = self.client.get(response.headers["Location"], follow_redirects=False)
            self.context.message = follow_response.get_data(as_text=True)
        else:
            self.context.message = response.get_data(as_text=True)

    def assign_task_to_process_row(
        self,
        login: str,
        process_id: str,
        row_id: str,
        task_id: str,
    ) -> None:
        self.force_auth_as(clean(login))
        response = self.client.post(
            f"/time-tracking/processes/{clean(process_id)}/rows/{clean(row_id)}/task",
            json={"task_id": int(clean(task_id))},
            follow_redirects=False,
        )
        self.context.response = response
        self.context.message = response.get_data(as_text=True)
        payload = response.get_json(silent=True) or {}
        self.context.last_assigned_task_id = payload.get("task_id")

    def store_excel_rows_as_upload(self, file_name: str, rows: list[dict]) -> None:
        from tests.bdd.excel_helpers import build_xlsx_bytes

        self.store_upload_file(clean(file_name), build_xlsx_bytes(rows))

    def create_process_from_prepared_upload(self, login: str, file_name: str) -> None:
        from app.models import TimeTrackingProcess, User

        self.ensure_user_redmine_credentials(login)
        user = User.query.filter_by(login=clean(login)).first()
        before_ids = {
            process.id
            for process in TimeTrackingProcess.query.filter_by(user_id=user.id).all()
        }
        self.upload_time_tracking_file(login, file_name)
        created = (
            TimeTrackingProcess.query.filter_by(user_id=user.id)
            .order_by(TimeTrackingProcess.id.desc())
            .all()
        )
        new_processes = [process for process in created if process.id not in before_ids]
        if not new_processes:
            raise AssertionError("Новый процесс импорта не был создан.")
        self.context.last_created_process_id = new_processes[0].id

    def cancel_process(self, login: str, process_id: str) -> None:
        self.force_auth_as(clean(login))
        response = self.client.post(
            f"/time-tracking/processes/{clean(process_id)}/cancel",
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = response.get_data(as_text=True)

    def rematch_process(self, login: str, process_id: str) -> None:
        self.force_auth_as(clean(login))
        response = self.client.post(
            f"/time-tracking/processes/{clean(process_id)}/rematch",
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = self._collect_response_messages(response, follow_location=False)

    def rollback_process(self, login: str, process_id: str) -> None:
        from app.redmine.client import clear_time_entry_delete_request_log

        self.ensure_user_redmine_credentials(login)
        self.force_auth_as(clean(login))
        clear_time_entry_delete_request_log()
        response = self.client.post(
            f"/time-tracking/processes/{clean(process_id)}/rollback",
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = self._collect_response_messages(response, follow_location=False)

    def post_process(self, login: str, process_id: str) -> None:
        from app.redmine.client import clear_time_entry_request_log

        self.ensure_user_redmine_credentials(login)
        self.force_auth_as(clean(login))
        clear_time_entry_request_log()
        response = self.client.post(
            f"/time-tracking/processes/{clean(process_id)}/post",
            follow_redirects=True,
        )
        self.context.response = response
        self.context.redirect_location = response.headers.get("Location", "")
        self.context.message = self._collect_response_messages(response, follow_location=False)

    def mock_time_entry_for_row(
        self,
        row_id: str,
        *,
        mode: str,
        error: str | None = None,
        time_entry_id: str | None = None,
    ) -> None:
        from app.models import TimeTrackingProcessRow

        row = db.session.get(TimeTrackingProcessRow, int(clean(row_id)))
        if row is None:
            raise AssertionError(f"Строка процесса '{row_id}' не найдена.")
        mock = {"mode": mode}
        if error:
            mock["error"] = error
        if time_entry_id:
            mock["time_entry_id"] = int(clean(time_entry_id))
        self.context.redmine_time_entry_mocks[f"row:{row.id}"] = mock
        if row.task is not None:
            self.context.redmine_time_entry_mocks[f"issue:{row.task.redmine_issue_id}"] = mock
            self.context.time_entry_issue_to_row[row.task.redmine_issue_id] = row.id

    def mock_time_entry_delete(self, time_entry_id: str, *, mode: str, error: str | None = None) -> None:
        if not hasattr(self.context, "redmine_time_entry_delete_mocks"):
            self.context.redmine_time_entry_delete_mocks = {}
        mock = {"mode": mode}
        if error:
            mock["error"] = error
        self.context.redmine_time_entry_delete_mocks[int(clean(time_entry_id))] = mock
