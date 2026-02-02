
--------------------------------------------
#Part 1 Code review findings and improvements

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

#Part 2 Improve reliability (Retry handling)
What I chose
For Part 2 I implemented basic retry handling for failed syncs.
In Part 1  I already made the sync idempotent (unique external_id + update_or_create + atomic DB writes). The next impactful reliability improvement for a real task sync service is handling transient upstream failures with retries.

In production external integrations fail for reasons that are often temporary (timeouts, intermittent upstream errors, rate limits). A sync service that fails immediately on the first upstream error becomes noisy and unreliable. Basic retries are a pragmatic way to significantly improve success rates without doing too much.
This also aligns with the dashboard requirement later “retry failed syncs” so implementing backend retry behaviour early reduces risk and keeps the frontend implementation simple.
What changed
1. Retry loop inside sync_tasks. The sync now attempts the external fetch + DB upsert up to SYNC_MAX_ATTEMPTS times (default: 3). Retries are performed only for ExternalSyncError (expected transient failure category). Unexpected exceptions are not retried; theyre treated as bugs and logged with traceback.
2. Atomic writes per attempt
Each attempt keeps the database changes inside transaction.atomic(). That means: no partial writes are committed. Every attempt is “all or nothing”. Retrying will not corrupt state and remains safe alongside idempotent upserts
3. Visibility: attempts
SyncRun now stores:
-Attempts: the number of attempts used for that sync run
This makes retry behavior visible in: /api/sync/status/ & the dashboard “Last sync status” panel
4. Failure paths never crash the API
For a project to be reliable: the sync endpoint should not crash and leak an HTML 500 page. The sync_tasks() function always returns a completed SyncRun with:
-status=success on success
-status=failed on final failure after last attempt
-message and error_type populated for diagnosis


Retry behavior is configurable via environment variables:
-SYNC_MAX_ATTEMPTS (default 3) - total attempts
-SYNC_RETRY_BACKOFF_SECONDS (default 0.2) - base backoff used between attempts
-SYNC_SIMULATE_FAILURE=1 -enables failure simulation for testing retry behaviour locally

--------------------------------------------------

#Part 3 Small feature: Task listing with basic filtering

What I implemented
For Part 3 I enhanced the existing GET /api/tasks/ endpoint to support basic filtering and sorting. The original endpoint returned all tasks with no way to narrow results which becomes impractical as the dataset grows 

Supported query parameters

-status - filter by exact status 	Example: GET /api/tasks/?status=done
-external_id - filter by exact external id 	Example: GET /api/tasks/?external_id=ext-1
-q - substring search across external_id and title 	Example: GET /api/tasks/?q=Task
-updated_after -filter tasks with updated_at >= updated_after 	Example: GET /api/tasks/?updated_after=2026-02-01T00:00:00Z
-updated_before - filter tasks with updated_at <= updated_before  	Example: GET /api/tasks/?updated_before=2026-02-01T23:59:59Z
-order - sorting by updated timestamp (updated_at or -updated_at) 	Default: -updated_at 	Example: GET /api/tasks/?order=updated_at
-limit -cap the number of returned rows 	Default: 200, Max: 500 	Example: GET /api/tasks/?limit=50

Error handling
If an invalid parameter is provided, the endpoint returns a 400 with a clear JSON error message. Examples:
-Invalid datetime: GET /api/tasks/?updated_after=not-a-date ->400
-Invalid order value: GET /api/tasks/?order=title ->400

Why this approach
-Keeps the endpoint response format the same (simple JSON list), so the existing dashboard continues to work.
-Adds filtering options that are common when troubleshooting sync results (exmpl “show only done tasks” or “show tasks updated since a date”).
-Avoids overcomplicated/overenginering(no custom filter framework, no heavy pagination changes) while still being practical and testable.

--------------------------------------------------------

#Part 4 Quality
Automated test

Added a meaningful automated test for the sync flow focusing on reliability and data integrity.
-Validates POST /api/sync/ returns JSON (no HTML 500 page leaks)
-Exercises retry behaviour in a deterministic way (simulate one transient failure, then succeed)
-Confirms idempotent task upsert (no duplicate tasks created)

Run tests: python manage.py test

Assumptions
-external_id uniquely identifies a task across sync runs.
-The external system is simulated and returns a small fixed set of tasks for this exercise.
-Sync runs synchronously via the API.
-SQLite is acceptable for local development.

Tradeoffs
-Retries happen in-request for simplicity; in production this would likely be async to avoid blocking web workers.
-Backoff is intentionally simple and configurable; production would add exponential backoff + jitter and clearer retryable/non-retryable error categorization.
-Task filtering uses lightweight query params and a limit cap; full pagination can be added later if the dataset grows.

Next steps
-Add async job execution and richer run metrics (duration, per-step timings).
-Add structured logging.
-Expand tests (filtering endpoint, failure-after-max-attempts case, delete endpoint once added).
-Implement the remaining dashboard requirements (retry action, delete tasks, improved UI feedback).

----------------------------------------------------

#Frontend dashboard
Dashboard enhancements (required + optional)

The dashboard was upgraded to make it usable for validating sync behaviour and troubleshooting issues.
Required features implemented:

-Retry failed sync: If the latest sync run is failed, the dashboard shows a “Retry last failed sync” button. It triggers the same sync endpoint and refreshes status + tasks after completion. try : SYNC_SIMULATE_FAILURE=1 SYNC_MAX_ATTEMPTS=1 python manage.py runserver

-Delete tasks: Each task row includes a Delete action that calls DELETE /api/tasks/<id>/ and refreshes the list.

-Better user feedback: Improved error handling so failures show a clear message (alert banner + raw response panel). Buttons are disabled during in-flight requests to avoid double submits.

Optional UI enhancements implemented
-Real-time status updates: The dashboard polls GET /api/sync/status/ every few seconds so the “Last sync status” panel stays current. Inspect it via Network
-Keyboard shortcuts: S = sync, R = refresh tasks, L = load status, E = export CSV, D = toggle dark mode.
-Export tasks as CSV: Exports the currently displayed tasks (respecting filters) as tasks.csv.
-Dark mode: Theme toggle persisted in localStorage.

Note about delete behavior (expected)
Tasks are synced from a seed. Deleting a task removes it locally, but if the external system still returns that task, the next sync will re-create it. This matches typical “sync-from-source” behaviour unless we manipulate the seed in backend. (I assumed this is the expected functionality since it was mentioned only in the frontend section of the challenge)

---------------------------------------------

#Setup & Run (Local)

Requirements
    Python 3.8+
p   ip / venv 

1) Clone and enter the project
    git clone <https://github.com/artonjakupi16-de/Incodeks_Challenge.git>
    cd incodeks-task-sync-django-challenge

2) Create and activate a virtual environment
macOS / Linux:

	python -m venv .venv
	source .venv/bin/activate

Windows (PowerShell):

	python -m venv .venv
	.venv\Scripts\Activate.ps1

3) Install dependencies

	pip install -r requirements.txt

4) Run migrations

	python manage.py migrate

5) Start the development server

	python manage.py runserver

6) Open the dashboard
	-Dashboard UI: http://127.0.0.1:8000/
Useful API endpoints
	-POST /api/sync/ ->trigger sync (returns a detailed result)
	-GET /api/sync/status/ ->last sync run details
	-GET /api/tasks/ ->list tasks (supports filtering via query params)
	-DELETE /api/tasks/<id>/ -> delete task locally

Run tests

	python manage.py test

Simulate transient sync failures (for retry demo)
If your implementation supports environment variables:

	SYNC_SIMULATE_FAILURE=1 python manage.py runserver
To force a failure outcome (useful to see the “Retry last failed sync” button), run with a single attempt:

	SYNC_SIMULATE_FAILURE=1 SYNC_MAX_ATTEMPTS=1 python manage.py runserver