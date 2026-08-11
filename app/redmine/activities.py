from dataclasses import dataclass
from typing import Optional

from app.extensions import db
from app.models import Activity
from app.redmine.client import fetch_time_entry_activities, normalize_base_url


ACTIVITY_SYNC_ERROR_MESSAGE = "Не удалось синхронизировать справочник Activity"


@dataclass
class ActivitySyncResult:
    ok: bool
    error_code: Optional[str] = None


def sync_activities_for_base_url(api_key: str, base_url: str) -> ActivitySyncResult:
    normalized_base_url = normalize_base_url(base_url)
    if not normalized_base_url:
        return ActivitySyncResult(ok=True)

    activities, error_code = fetch_time_entry_activities(api_key, normalized_base_url)
    if error_code is not None:
        return ActivitySyncResult(ok=False, error_code=error_code)

    seen_redmine_ids: set[int] = set()
    for item in activities:
        redmine_id = int(item["redmine_id"])
        name = item["name"]
        seen_redmine_ids.add(redmine_id)

        existing = Activity.query.filter_by(
            base_url=normalized_base_url,
            redmine_id=redmine_id,
        ).first()
        if existing is None:
            db.session.add(
                Activity(
                    redmine_id=redmine_id,
                    name=name,
                    base_url=normalized_base_url,
                    is_active=True,
                    is_default=False,
                )
            )
        else:
            existing.name = name
            existing.is_active = True

    if seen_redmine_ids:
        stale_activities = Activity.query.filter(
            Activity.base_url == normalized_base_url,
            Activity.redmine_id.notin_(seen_redmine_ids),
        ).all()
    else:
        stale_activities = Activity.query.filter_by(base_url=normalized_base_url).all()

    for activity in stale_activities:
        activity.is_active = False

    db.session.commit()
    return ActivitySyncResult(ok=True)


def set_default_activity(activity: Activity) -> None:
  # AICODE-NOTE: В рамках одного base_url допускается только одна default activity.
    Activity.query.filter(
        Activity.base_url == activity.base_url,
        Activity.id != activity.id,
    ).update({Activity.is_default: False})
    activity.is_default = True
    db.session.commit()


def validate_default_activities_for_base_url(base_url: str) -> bool:
    normalized_base_url = normalize_base_url(base_url)
    default_count = Activity.query.filter_by(
        base_url=normalized_base_url,
        is_default=True,
    ).count()
    return default_count <= 1
