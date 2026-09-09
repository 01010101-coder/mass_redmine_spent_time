from datetime import datetime


def mark_redmine_connection_success(user) -> bool:
    if not user.has_redmine_profile_settings:
        return False
    user.redmine_connection_ok = True
    user.redmine_connection_error_code = None
    user.redmine_connection_checked_at = datetime.utcnow()
    return True
