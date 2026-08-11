import os

import click
from flask.cli import with_appcontext

from app.db_upgrade import upgrade_schema
from app.extensions import db
from app.models import User


@click.command("init-db")
@with_appcontext
def init_db_command():
    db.create_all()
    upgrade_schema()
    click.echo("База данных инициализирована.")


@click.command("seed-admin")
@click.option("--login", default=lambda: os.getenv("ADMIN_LOGIN", ""))
@click.option("--password", default=lambda: os.getenv("ADMIN_PASSWORD", ""))
@with_appcontext
def seed_admin_command(login: str, password: str):
    # AICODE-NOTE: Первый администратор создается отдельной командой seed.
    db.create_all()
    upgrade_schema()
    if not login or not password:
        raise click.ClickException("Укажите --login и --password (или ADMIN_LOGIN/ADMIN_PASSWORD).")
    if len(password) < 8:
        raise click.ClickException("Минимальная длина пароля составляет 8.")

    existing = User.query.filter_by(login=login).first()
    if existing:
        click.echo(f"Администратор '{login}' уже существует.")
        return

    admin = User(login=login, role="admin", must_change_password=False, is_active=True)
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    click.echo(f"Администратор '{login}' создан.")
