"""Update checker helpers."""

from __future__ import annotations

import unittest
from unittest import mock

import updates


class UpdateHelpers(unittest.TestCase):
    def test_is_newer(self):
        self.assertTrue(updates.is_newer("autobiz-v0.3.0", "0.2.0"))
        self.assertFalse(updates.is_newer("autobiz-v0.2.0", "0.2.0"))
        self.assertFalse(updates.is_newer("autobiz-v0.1.9", "0.2.0"))

    def test_check_for_update_handles_http_error(self):
        with mock.patch("updates.urllib.request.urlopen", side_effect=Exception("offline")):
            result = updates.check_for_update()
        self.assertFalse(result["ok"])
        self.assertEqual(result["current_version"], updates.APP_VERSION)


if __name__ == "__main__":
    unittest.main()
