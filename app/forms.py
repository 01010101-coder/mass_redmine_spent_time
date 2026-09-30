from flask_wtf import FlaskForm
from wtforms import PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, EqualTo, Length


_INPUT_CLASS = {"class": "input"}
_PASSWORD_CLASS = {"class": "input", "type": "password"}


class LoginForm(FlaskForm):
    login = StringField(
        "Логин",
        validators=[DataRequired(message="Логин обязателен")],
        render_kw=_INPUT_CLASS,
    )
    password = PasswordField(
        "Пароль",
        validators=[DataRequired(message="Пароль обязателен")],
        render_kw=_PASSWORD_CLASS,
    )
    submit = SubmitField("Войти")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField(
        "Текущий пароль",
        validators=[DataRequired(message="Текущий пароль обязателен")],
        render_kw=_PASSWORD_CLASS,
    )
    new_password = PasswordField(
        "Новый пароль",
        validators=[
            DataRequired(message="Новый пароль обязателен"),
            Length(min=8, message="Минимальная длина пароля составляет 8"),
        ],
        render_kw=_PASSWORD_CLASS,
    )
    confirm_password = PasswordField(
        "Подтверждение нового пароля",
        validators=[
            DataRequired(message="Подтверждение пароля обязательно"),
            EqualTo("new_password", message="Подтверждение пароля не совпадает"),
        ],
        render_kw=_PASSWORD_CLASS,
    )
    submit = SubmitField("Сменить пароль")


class AdminCreateUserForm(FlaskForm):
    login = StringField(
        "Логин",
        validators=[DataRequired(message="Логин обязателен")],
        render_kw=_INPUT_CLASS,
    )
    temporary_password = PasswordField(
        "Временный пароль",
        validators=[
            DataRequired(message="Временный пароль обязателен"),
            Length(min=8, message="Минимальная длина пароля составляет 8"),
        ],
        render_kw=_PASSWORD_CLASS,
    )
    role = SelectField(
        "Роль",
        choices=[("user", "Пользователь"), ("admin", "Администратор")],
        default="user",
    )
    submit = SubmitField("Создать пользователя")


class AdminResetPasswordForm(FlaskForm):
    new_password = PasswordField(
        "Новый пароль",
        validators=[
            DataRequired(message="Новый пароль обязателен"),
            Length(min=8, message="Минимальная длина пароля составляет 8"),
        ],
        render_kw=_PASSWORD_CLASS,
    )
    submit = SubmitField("Сбросить пароль")


class ProfileForm(FlaskForm):
    login = StringField(
        "Логин",
        validators=[DataRequired(message="Логин обязателен")],
        render_kw={**_INPUT_CLASS, "data-field": "login"},
    )
    password_old = PasswordField(
        "Текущий пароль",
        render_kw={**_PASSWORD_CLASS, "data-field": "password_old", "autocomplete": "current-password"},
    )
    password_new = PasswordField(
        "Новый пароль",
        render_kw={**_PASSWORD_CLASS, "data-field": "password_new", "autocomplete": "new-password"},
    )
    redmine_api = PasswordField(
        "Redmine API ключ",
        render_kw={
            **_PASSWORD_CLASS,
            "data-field": "redmine-api",
            "autocomplete": "off",
        },
    )
    redmine_base_url = StringField(
        "Base URL",
        render_kw={
            **_INPUT_CLASS,
            "data-field": "base-url",
            "autocomplete": "url",
        },
    )
    submit = SubmitField(
        "Сохранить",
        render_kw={"id": "profile-save-btn", "data-action": "save-profile", "disabled": True},
    )


class TaskForm(FlaskForm):
    title = StringField(
        "Название",
        validators=[DataRequired(message="Название обязательно")],
        render_kw={**_INPUT_CLASS, "data-field": "title"},
    )
    redmine_issue_id = StringField(
        "Номер задачи в redmine",
        validators=[DataRequired(message="Номер задачи в redmine обязателен")],
        render_kw={**_INPUT_CLASS, "data-field": "redmine_issue_id"},
    )
    redmine_issue_title = StringField(
        "Название в Redmine",
        render_kw={
            **_INPUT_CLASS,
            "data-field": "redmine_issue_title",
            "readonly": True,
        },
    )
    activity_id = SelectField(
        "Activity",
        coerce=int,
        validators=[DataRequired(message="Activity обязательна")],
        render_kw={"data-field": "activity_id"},
    )
    comment = TextAreaField(
        "Комментарий",
        render_kw={**_INPUT_CLASS, "data-field": "comment"},
    )
    submit = SubmitField("Сохранить")


class TaskAliasForm(FlaskForm):
    alias = StringField(
        "Alias",
        validators=[DataRequired(message="Alias обязателен")],
        render_kw={**_INPUT_CLASS, "data-field": "alias"},
    )
    submit = SubmitField("Добавить alias")
