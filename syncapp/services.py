import logging
import os
from django.db import transaction
from django.utils import timezone

from .models import Task, SyncRun

logger = logging.getLogger(__name__)


class ExternalSyncError(Exception):
    pass


def fetch_external_tasks():
    # Simulates fetching tasks from an external system.
    return [
        {"id": "ext-1", "title": "Task A", "status": "todo"},
        {"id": "ext-2", "title": "Task B", "status": "done"},
    ]


def _should_simulate_failure(simulate_failure=None) -> bool:
    if simulate_failure is not None:
        return bool(simulate_failure)
    return os.getenv("SYNC_SIMULATE_FAILURE", "0") in ("1", "true", "True", "yes", "YES")


def sync_tasks(*, simulate_failure=None) -> SyncRun:
    run = SyncRun.objects.create(status="running")

    total = 0
    created = 0
    updated = 0

    try:
        tasks = fetch_external_tasks()
        total = len(tasks)

        if _should_simulate_failure(simulate_failure):
            raise ExternalSyncError("Simulated sync failure")

        with transaction.atomic():
            for t in tasks:
                _, was_created = Task.objects.update_or_create(
                    external_id=t["id"],
                    defaults={"title": t["title"], "status": t["status"]},
                )
                if was_created:
                    created += 1
                else:
                    updated += 1

        run.status = "success"
        run.message = "Sync completed"
        run.error_type = ""
        run.total_tasks = total
        run.created_tasks = created
        run.updated_tasks = updated

    except Exception as exc:
        if isinstance(exc, ExternalSyncError):
            logger.warning("Sync failed: %s", str(exc), extra={"sync_run_id": run.id})
        else:
            logger.exception("Sync failed", extra={"sync_run_id": run.id})

        run.status = "failed"
        run.message = str(exc)
        run.error_type = exc.__class__.__name__
        run.total_tasks = total

        run.created_tasks = created
        run.updated_tasks = updated

    finally:
        run.finished_at = timezone.now()
        run.save()

    return run
