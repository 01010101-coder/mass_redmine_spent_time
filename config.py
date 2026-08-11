import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///app.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    REDMINE_API_ENCRYPTION_KEY = os.getenv(
        "REDMINE_API_ENCRYPTION_KEY",
        "dev-redmine-api-encryption-key",
    )
