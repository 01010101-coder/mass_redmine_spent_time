from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.extensions import db
from app.forms import ChangePasswordForm, LoginForm
from app.models import User


auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        if current_user.must_change_password:
            return redirect(url_for("auth.change_password"))
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(login=form.login.data.strip()).first()
        if user and user.is_active and user.check_password(form.password.data):
            login_user(user)
            if user.must_change_password:
                return redirect(url_for("auth.change_password"))
            return redirect(url_for("main.index"))
        flash("Неверный логин или пароль", "error")
        return render_template("auth/login.html", form=form), 401

    if form.is_submitted() and not form.validate():
        flash("Неверный логин или пароль", "error")
        return render_template("auth/login.html", form=form), 422

    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@auth_bp.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if not current_user.must_change_password:
        return redirect(url_for("main.index"))

    form = ChangePasswordForm()
    if form.validate_on_submit():
        if not current_user.check_password(form.current_password.data):
            flash("Текущий пароль указан неверно", "error")
            return render_template("auth/change_password.html", form=form), 422

        current_user.set_password(form.new_password.data)
        current_user.must_change_password = False
        db.session.commit()
        flash("Пароль успешно изменен", "success")
        return redirect(url_for("main.index"))

    if form.is_submitted() and not form.validate():
        return render_template("auth/change_password.html", form=form), 422

    return render_template("auth/change_password.html", form=form)
