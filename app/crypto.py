import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from flask import current_app


def _build_fernet() -> Fernet:
    raw_key = current_app.config["REDMINE_API_ENCRYPTION_KEY"]
    derived_key = base64.urlsafe_b64encode(hashlib.sha256(raw_key.encode("utf-8")).digest())
    return Fernet(derived_key)


def encrypt_secret(value: str) -> str:
    # AICODE-NOTE: redmine-api шифруется симметрично перед записью в БД.
    if not value:
        return ""
    return _build_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    if not value:
        return ""
    try:
        return _build_fernet().decrypt(value.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Не удалось расшифровать redmine api ключ.") from exc
