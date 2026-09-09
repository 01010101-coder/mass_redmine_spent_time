from app.extensions import db
from app.models import Activity, Task
from app.redmine.connection_status import mark_redmine_connection_success
from app.redmine.client import RedmineIssueResult, fetch_issue, normalize_base_url


def resolve_activity_for_user(user, activity_redmine_id: int) -> Activity | None:
    user_base_url = normalize_base_url(user.redmine_base_url or "")
    if not user_base_url:
        return Activity.query.filter_by(redmine_id=activity_redmine_id, is_active=True).first()
    return Activity.query.filter_by(
        redmine_id=activity_redmine_id,
        base_url=user_base_url,
        is_active=True,
    ).first()


def resolve_activity_by_name_for_user(user, activity_name: str) -> Activity | None:
    user_base_url = normalize_base_url(user.redmine_base_url or "")
    query = Activity.query.filter_by(name=activity_name, is_active=True)
    if user_base_url:
        query = query.filter_by(base_url=user_base_url)
    return query.first()


def lookup_redmine_issue(user, issue_id: int) -> RedmineIssueResult:
    api_key = user.get_redmine_api_key() or ""
    base_url = user.redmine_base_url or "https://redmine.test.local"
    result = fetch_issue(api_key, base_url, issue_id)
    if result.ok and mark_redmine_connection_success(user):
        db.session.commit()
    return result


def user_owns_task(user, task: Task | None) -> bool:
    return task is not None and task.user_id == user.id
