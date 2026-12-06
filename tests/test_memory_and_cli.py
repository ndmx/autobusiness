"""Memory surface and CLI wiring."""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import config as cfg
import memory_store


class MemoryStoreTests(unittest.TestCase):
    def test_memory_summary_shape(self):
        summary = memory_store.memory_summary()
        self.assertIn("runs", summary)
        self.assertIn("top_seen", summary)
        self.assertIn("jobs", summary)
        self.assertIsInstance(summary["runs"], list)

    def test_open_data_dir_creates_runs(self):
        path = memory_store.open_data_dir()
        self.assertTrue(path.exists())
        self.assertEqual(path.name, "runs")


class OnboardingTests(unittest.TestCase):
    def test_needs_onboarding_when_resolve_fails(self):
        with mock.patch.object(cfg, "resolve_api_key", side_effect=ValueError("missing")):
            self.assertTrue(memory_store.needs_onboarding({"scoring": {"provider": "anthropic", "api_key": ""}}))

    def test_needs_onboarding_false_when_key_resolves(self):
        with mock.patch.object(cfg, "resolve_api_key", return_value="sk-test"):
            self.assertFalse(memory_store.needs_onboarding({"scoring": {"provider": "anthropic", "api_key": ""}}))


class AppRouteTests(unittest.TestCase):
    def test_memory_and_status_routes(self):
        from app import app

        client = app.test_client()
        status = client.get("/status")
        self.assertEqual(status.status_code, 200)
        body = status.get_json()
        self.assertIn("agent", body)
        self.assertIn("needs_onboarding", body)

        memory = client.get("/memory")
        self.assertEqual(memory.status_code, 200)
        self.assertIn(b"Persistent local memory", memory.data)

        api = client.get("/api/memory")
        self.assertEqual(api.status_code, 200)
        self.assertTrue(api.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
