from sqlalchemy.exc import IntegrityError
from flask import Blueprint, flash, redirect, render_template, url_for, abort

from app.authz import admin_required
from app.extensions import db
from app.forms import AdminCreateUserForm, AdminResetPasswordForm
from app.models import User


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/users", methods=["GET"])
@admin_required
def users():
    return render_template(
        "admin/users.html",
        users=User.query.order_by(User.created_at.desc()).all(),
    )


@admin_bp.route("/users/create", methods=["GET", "POST"])
@admin_required
def create_user():
    form = AdminCreateUserForm()
    if form.validate_on_submit():
        user = User(
            login=form.login.data.strip(),
            role=form.role.data,
            must_change_password=True,
            is_active=True,
        )
        user.set_password(form.temporary_password.data)
        db.session.add(user)

        try:
            db.session.commit()
            flash(f"Пользователь '{user.login}' создан", "success")
            return redirect(url_for("admin.users"))
        except IntegrityError:
            db.session.rollback()
            flash("Логин уже занят", "error")
            return render_template("admin/create_user.html", form=form), 422

    if form.is_submitted() and not form.validate():
        return render_template("admin/create_user.html", form=form), 422

    return render_template("admin/create_user.html", form=form)


@admin_bp.route("/users/<int:user_id>", methods=["GET"])
@admin_required
def user_detail(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)
    reset_form = AdminResetPasswordForm()
    return render_template("admin/user_detail.html", user=user, reset_form=reset_form)


@admin_bp.route("/users/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def reset_password(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        abort(404)

    form = AdminResetPasswordForm()
    if form.validate_on_submit():
        # AICODE-NOTE: Сброс пароля админом всегда возвращает must_change_password=true.
        user.set_password(form.new_password.data)
        user.must_change_password = True
        db.session.commit()
        flash("Пароль пользователя успешно сброшен", "success")
        return redirect(url_for("admin.user_detail", user_id=user.id))

    if form.is_submitted() and not form.validate():
        return render_template("admin/user_detail.html", user=user, reset_form=form), 422

    return redirect(url_for("admin.user_detail", user_id=user.id))
