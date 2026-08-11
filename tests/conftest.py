import pytest

pytest_plugins = ["tests.bdd.shared_steps"]

from app import create_app
from app.extensions import db


@pytest.fixture()
def app():
    class TestConfig:
        TESTING = True
        WTF_CSRF_ENABLED = False
        SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SECRET_KEY = "test-secret-key"
        REDMINE_API_ENCRYPTION_KEY = "test-redmine-api-encryption-key"

    app_instance = create_app(TestConfig)
    with app_instance.app_context():
        yield app_instance
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()
