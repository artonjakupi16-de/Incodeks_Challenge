import logging
import os
import time

from django.db import transaction
from django.utils import timezone

from .models import Task, SyncRun

logger = logging.getLogger(__name__)


class ExternalSyncError(Exception):
    """Represents a transient failure communicating with the external system."""


def fetch_external_tasks():
    # Simulates fetching tasks from an external system.
    return [
        {"id": "ext-1", "title": "Task A", "status": "todo"},
        {"id": "ext-2", "title": "Task B", "status": "done"},
    ]


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _should_simulate_failure(simulate_failure=None) -> bool:
    """
    Failure simulation is opt-in so the app behaves predictably by default.
    Enable via:
      -simulate_failure=True, OR
      -SYNC_SIMULATE_FAILURE=1
    """
    if simulate_failure is not None:
        return bool(simulate_failure)
    return os.getenv("SYNC_SIMULATE_FAILURE", "0") in ("1", "true", "True", "yes", "YES")


def sync_tasks(*, simulate_failure=None) -> SyncRun:
    """
    Part 2 reliability improvement

    - Retry only ExternalSyncError.
    - Dont crash the API for expected failures-> we return a SyncRun that tells the message.
    - We keep DB writes atomic per attempt (all or nothing)
    """
    run = SyncRun.objects.create(status="running")

    max_attempts = max(1, _env_int("SYNC_MAX_ATTEMPTS", 3))
    backoff_seconds = max(0.0, _env_float("SYNC_RETRY_BACKOFF_SECONDS", 0.2))

    total = 0
    created = 0
    updated = 0

    simulate = _should_simulate_failure(simulate_failure)

    last_exc = None

    try:
        for attempt in range(1, max_attempts + 1):
            run.attempts = attempt
            run.save(update_fields=["attempts"])

            try:
                tasks = fetch_external_tasks()
                total = len(tasks)

                # Simulate flaky upstream in a realistic way: fail the first attempt only.
                # This lets us demonstrate retries without making the app "always broken".
                if simulate and attempt == 1:
                    raise ExternalSyncError("Simulated upstream failure (first attempt)")

                created = 0
                updated = 0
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

                # Success-> record and stop retrying
                run.status = "success"
                run.message = "Sync completed" if attempt == 1 else f"Sync completed after {attempt} attempts"
                run.error_type = ""
                run.total_tasks = total
                run.created_tasks = created
                run.updated_tasks = updated
                break

            except ExternalSyncError as exc:
                last_exc = exc
                logger.warning(
                    "Sync attempt %s/%s failed: %s",
                    attempt,
                    max_attempts,
                    str(exc),
                    extra={"sync_run_id": run.id},
                )

                if attempt < max_attempts:
                    time.sleep(backoff_seconds * attempt)
                    continue

                # Last attempt failed-> we dont raise further, we mark the SyncRun as failed below
                run.status = "failed"
                run.message = f"Failed after {attempt} attempts: {str(exc)}"
                run.error_type = exc.__class__.__name__
                run.total_tasks = total
                run.created_tasks = 0
                run.updated_tasks = 0

        # Defensive->never leave a finished run stuck in "running"
        if run.status == "running":
            run.status = "failed"
            run.message = "Sync ended without a final status; marking as failed for safety."
            run.error_type = "InternalSyncError"
            run.total_tasks = total
            run.created_tasks = 0
            run.updated_tasks = 0

    except Exception as exc:
        logger.exception("Unexpected sync failure", extra={"sync_run_id": run.id})
        run.status = "failed"
        run.message = str(exc)
        run.error_type = exc.__class__.__name__
        run.total_tasks = total
        run.created_tasks = 0
        run.updated_tasks = 0

    finally:
        run.finished_at = timezone.now()
        run.save()

    return run
