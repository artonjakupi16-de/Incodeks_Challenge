# Incodeks Task Sync – Coding Challenge

**See [CHALLENGE.md](CHALLENGE.md) for the full challenge brief.**

This is your own **README.md**, replace this file as part of your submission. Your README must include setup/run instructions and the sections described in CHALLENGE.md (Part 1, Part 2, Part 4, and Submission).


--------------------------------------------
Part 1 Code review findings and improvements

Issue 1  Duplicate Task records created on every sync
syncapp/services.py + syncapp/models.py ->The sync loop always called Task.objects.create(). Since there was no uniqueness constraint every sync inserted another row for the same external task causing duplicates over time.

What I changed:
Enforced uniqueness at the database level: Task.external_id marked as unique=True + index
Switched sync logic from create() to idempotent upsert: Task.objects.update_or_create(external_id=..., defaults=...) -> even if app code regresses later the DB prevents duplicates.


Issue 2 Migration failure when adding the unique constraint (existing duplicates)
syncapp/migrations/0002_sync_improvements.py -> Adding unique=True failed with: django.db.utils.IntegrityError: UNIQUE constraint failed: ... external_id because the database already contained duplicate external_id values created by earlier sync runs.

What I changed:
Added a data migration step before enforcing uniqueness: Deduplicate tasks by keeping the newest record per external_id and deleting the rest, then apply AlterField(unique=True).


Issue 3 Inconsistent sync results / confusing outcomes during failures
syncapp/services.py ->the sync created DB rows first then simulated external failures randomly afterwards. SyncRun marked as failed but DB already partially changed. did it sync or not?

What I changed:
Wrapped DB writes in transaction.atomic() so partial writes dont persist.
Changed failure simulation to be opt-in (via SYNC_SIMULATE_FAILURE=1 or function argument) instead of random by default.
When failure simulation is enabled, it fails before DB writes, mimicking a real “external fetch failed” scenario.


Issue 4 Poor visibility into failures (API returned generic success)
syncapp/views.py + syncapp/models.py -> the sync trigger endpoint always returned a basic "sync triggered" response. When sync failed, the user had to find it indirectly or check logs. The user triggers sync but gets a success message even if it fails.

What I changed:
Extended SyncRun to store meaningful fields: error_type, message and basic counts (total_tasks, created_tasks, updated_tasks)
Updated POST /api/sync/ to return a meaningful payload: {ok, run}


Issue 5 Dashboard Raw response misleading (showed 200 even when sync failed)
syncapp/static/syncapp/js/dashboard.js ->The dashboard fetched /api/sync/status/ after actions and wrote its response into the Raw response box. Since status endpoint returns 200 the UI would show status 200 even when POST /api/sync/ actually returned 502.

What I changed:
Made “Raw response” reflect the last action endpoint (/api/sync/, /api/tasks/, /api/sync/status/) instead of being overwritten by status polling. Status and tasks refresh now update their own panels 

-------------------------------------------------------------