from flask import session

# AICODE-NOTE: Импорт трудозатрат хранится в сессии по user_id для изоляции данных пользователей.
SESSION_KEY = "time_tracking_imports"


def get_user_import(user_id: int) -> dict:
    all_imports = session.get(SESSION_KEY, {})
    return all_imports.get(str(user_id), {"rows": [], "skipped_count": 0})


def set_user_import(user_id: int, rows: list, skipped_count: int = 0) -> None:
    all_imports = dict(session.get(SESSION_KEY, {}))
    all_imports[str(user_id)] = {"rows": rows, "skipped_count": skipped_count}
    session[SESSION_KEY] = all_imports
    session.modified = True


def get_user_rows(user_id: int) -> list:
    return get_user_import(user_id).get("rows", [])
