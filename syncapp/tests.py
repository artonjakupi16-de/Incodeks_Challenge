from django.test import TestCase
import os
from unittest import mock

# TODO: Add meaningful tests for the sync functionality

from rest_framework.test import APIClient

from .models import Task


class SyncRetryTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_trigger_sync_retries_on_transient_failure_and_succeeds(self):
        with mock.patch.dict(
            os.environ,
            {
                "SYNC_SIMULATE_FAILURE": "1",
                "SYNC_MAX_ATTEMPTS": "3",
                "SYNC_RETRY_BACKOFF_SECONDS": "0",
            },
            clear=False,
        ):
            resp = self.client.post("/api/sync/", data={}, format="json")

        self.assertEqual(resp.status_code, 200, resp.content)
        payload = resp.json()

        self.assertTrue(payload["ok"])
        self.assertIn("run", payload)

        run = payload["run"]
        self.assertEqual(run["status"], "success")
        self.assertEqual(run["attempts"], 2)
        self.assertEqual(run["total_tasks"], 2)

        # Assert sync produced exactly the two expected tasks and did not duplicate.
        self.assertEqual(Task.objects.count(), 2)
        self.assertEqual(Task.objects.filter(external_id="ext-1").count(), 1)
        self.assertEqual(Task.objects.filter(external_id="ext-2").count(), 1)