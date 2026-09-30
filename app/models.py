from datetime import datetime
from decimal import Decimal

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.crypto import decrypt_secret, encrypt_secret
from app.extensions import db


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    login = db.Column(db.String(128), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=False)
    role = db.Column(db.String(16), nullable=False, default="user")
    must_change_password = db.Column(db.Boolean, nullable=False, default=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    redmine_api_encrypted = db.Column(db.Text, nullable=True)
    redmine_base_url = db.Column(db.String(512), nullable=True)
    redmine_connection_ok = db.Column(db.Boolean, nullable=True)
    redmine_connection_checked_at = db.Column(db.DateTime, nullable=True)
    redmine_connection_error_code = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    def set_password(self, raw_password: str) -> None:
        # AICODE-NOTE: Пароли всегда сохраняются только как hash.
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def has_redmine_api_key(self) -> bool:
        return bool(self.redmine_api_encrypted)

    @property
    def has_redmine_base_url(self) -> bool:
        return bool((self.redmine_base_url or "").strip())

    @property
    def has_redmine_profile_settings(self) -> bool:
        # AICODE-NOTE: Полная готовность профиля к работе с Redmine требует и api ключ, и base url.
        return self.has_redmine_api_key and self.has_redmine_base_url

    def set_redmine_api_key(self, raw_key: str | None) -> None:
        if not raw_key:
            self.redmine_api_encrypted = None
            return
        self.redmine_api_encrypted = encrypt_secret(raw_key)

    def get_redmine_api_key(self) -> str | None:
        if not self.redmine_api_encrypted:
            return None
        return decrypt_secret(self.redmine_api_encrypted)


class Activity(db.Model):
    __tablename__ = "activities"
    __table_args__ = (
        db.UniqueConstraint("base_url", "redmine_id", name="uq_activity_base_url_redmine_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    redmine_id = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(256), nullable=False)
    base_url = db.Column(db.String(512), nullable=False, index=True)
    is_default = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)


class Task(db.Model):
    __tablename__ = "tasks"
    __table_args__ = (
        db.UniqueConstraint("user_id", "title", name="uq_task_user_title"),
    )

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    # AICODE-NOTE: title — пользовательское «Название» задачи в системе; redmine_issue_title только справочно.
    title = db.Column(db.String(512), nullable=False, default="", server_default="")
    redmine_issue_id = db.Column(db.Integer, nullable=False, index=True)
    redmine_issue_title = db.Column(db.String(512), nullable=False)
    activity_id = db.Column(db.Integer, db.ForeignKey("activities.id"), nullable=False)
    hours = db.Column(db.Numeric(10, 2), nullable=False)
    comment = db.Column(db.Text, nullable=True)
    is_archived = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    user = db.relationship("User", backref=db.backref("tasks", lazy=True))
    activity = db.relationship("Activity")
    aliases = db.relationship(
        "TaskAlias",
        backref="task",
        lazy=True,
        cascade="all, delete-orphan",
    )

    @property
    def hours_display(self) -> str:
        value = self.hours
        if isinstance(value, Decimal):
            normalized = format(value, "f")
            if "." in normalized:
                normalized = normalized.rstrip("0").rstrip(".")
            return normalized
        return str(value)


class TaskAlias(db.Model):
    __tablename__ = "task_aliases"
    __table_args__ = (
        db.UniqueConstraint("task_id", "alias", name="uq_task_alias"),
    )

    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=False, index=True)
    alias = db.Column(db.String(512), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)


class TimeTrackingProcess(db.Model):
    __tablename__ = "time_tracking_processes"

    STATUS_IN_PROGRESS = "in_progress"
    STATUS_POSTING = "posting"
    STATUS_COMPLETED = "completed"
    STATUS_FAILED = "failed"
    STATUS_CANCELLED = "cancelled"

    STATUS_LABELS = {
        STATUS_IN_PROGRESS: "В процессе",
        STATUS_POSTING: "Отправка",
        STATUS_COMPLETED: "Закончено",
        STATUS_FAILED: "Ошибка",
        STATUS_CANCELLED: "Отменено",
    }

    # AICODE-NOTE: Порядок статусов на главной: in_progress, failed, posting, completed, cancelled.
    STATUS_SORT_ORDER = {
        STATUS_IN_PROGRESS: 0,
        STATUS_FAILED: 1,
        STATUS_POSTING: 2,
        STATUS_COMPLETED: 3,
        STATUS_CANCELLED: 4,
    }

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    status = db.Column(db.String(32), nullable=False, default=STATUS_IN_PROGRESS, index=True)
    source_filename = db.Column(db.String(512), nullable=True)
    started_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)
    error_message = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    user = db.relationship("User", backref=db.backref("time_tracking_processes", lazy=True))
    rows = db.relationship(
        "TimeTrackingProcessRow",
        backref="process",
        lazy=True,
        cascade="all, delete-orphan",
        order_by="TimeTrackingProcessRow.row_number",
    )

    @property
    def status_label(self) -> str:
        return self.STATUS_LABELS.get(self.status, self.status)

    @property
    def is_read_only(self) -> bool:
        return self.status in {
            self.STATUS_COMPLETED,
            self.STATUS_CANCELLED,
            self.STATUS_POSTING,
        }

    @property
    def can_post(self) -> bool:
        return self.status in {self.STATUS_IN_PROGRESS, self.STATUS_FAILED}

    @property
    def can_cancel(self) -> bool:
        return self.status in {self.STATUS_IN_PROGRESS, self.STATUS_FAILED}

    @property
    def can_rollback(self) -> bool:
        # AICODE-NOTE: Кнопка «Откатить» доступна, если есть хотя бы одна отправленная строка.
        if self.status == self.STATUS_POSTING:
            return False
        return any(row.posted_to_redmine for row in self.rows)


class TimeTrackingProcessRow(db.Model):
    __tablename__ = "time_tracking_process_rows"
    __table_args__ = (
        db.UniqueConstraint("process_id", "row_number", name="uq_process_row_number"),
    )

    MATCH_AUTO_ALIAS = "auto_alias"
    MATCH_AUTO_TITLE = "auto_title"
    MATCH_MANUAL = "manual"
    MATCH_NONE = "none"

    id = db.Column(db.Integer, primary_key=True)
    process_id = db.Column(
        db.Integer,
        db.ForeignKey("time_tracking_processes.id"),
        nullable=False,
        index=True,
    )
    row_number = db.Column(db.Integer, nullable=False)
    name = db.Column(db.String(512), nullable=False)
    work_date = db.Column(db.String(32), nullable=False)
    duration = db.Column(db.String(64), nullable=False)
    task_id = db.Column(db.Integer, db.ForeignKey("tasks.id"), nullable=True)
    match_source = db.Column(db.String(32), nullable=False, default=MATCH_NONE)
    posted_to_redmine = db.Column(db.Boolean, nullable=False, default=False)
    redmine_time_entry_id = db.Column(db.Integer, nullable=True)
    post_error = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )

    task = db.relationship("Task")
