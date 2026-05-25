"""Tests for etl.list_data_files() — source-directory scanning and labelling."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import etl


def _make_json(path: Path, rows: int = 1) -> None:
    path.write_text(json.dumps([{"business_name": f"biz{i}"} for i in range(rows)]))


def _make_csv(path: Path) -> None:
    path.write_text("business_name,city\nFoo,Bar\n")


class TestListDataFiles(unittest.TestCase):
    def test_empty_project_dir_returns_empty_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = etl.list_data_files(Path(tmp))
        self.assertEqual(result, [], msg="Empty project dir should return an empty list")

    def test_scrapes_file_has_source_dir_scrapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            scrapes = tmp_path / "scrapes"
            scrapes.mkdir()
            _make_json(scrapes / "2026-01-01_120000_pennsylvania.json")

            result = etl.list_data_files(tmp_path)

        self.assertEqual(len(result), 1, msg="Should find exactly one file")
        self.assertEqual(
            result[0]["source_dir"],
            "scrapes",
            msg="File in scrapes/ should have source_dir='scrapes'",
        )

    def test_custom_data_file_has_source_dir_custom(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            custom = tmp_path / "custom_data"
            custom.mkdir()
            _make_csv(custom / "my_listings.csv")

            result = etl.list_data_files(tmp_path)

        self.assertEqual(len(result), 1, msg="Should find exactly one file")
        self.assertEqual(
            result[0]["source_dir"],
            "custom",
            msg="File in custom_data/ should have source_dir='custom'",
        )

    def test_uploads_file_has_source_dir_uploads(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            uploads = tmp_path / "data_uploads"
            uploads.mkdir()
            _make_json(uploads / "uploaded.json")

            result = etl.list_data_files(tmp_path)

        self.assertEqual(len(result), 1, msg="Should find exactly one file")
        self.assertEqual(
            result[0]["source_dir"],
            "uploads",
            msg="File in data_uploads/ should have source_dir='uploads'",
        )

    def test_project_root_data_file_has_source_dir_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            _make_json(tmp_path / "data_pa.json")

            result = etl.list_data_files(tmp_path)

        self.assertEqual(len(result), 1, msg="Should find exactly one file")
        self.assertEqual(
            result[0]["source_dir"],
            "project",
            msg="data_* file in project root should have source_dir='project'",
        )

    def test_raw_source_json_is_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            # raw_source.json matches data_*.json? No — but it IS in EXCLUDED_NAMES.
            # Also test a real data_ file alongside to confirm it IS included.
            (tmp_path / "raw_source.json").write_text("[]")
            _make_json(tmp_path / "data_pa.json")

            result = etl.list_data_files(tmp_path)

        names = [f["name"] for f in result]
        self.assertNotIn(
            "raw_source.json",
            names,
            msg="raw_source.json must never appear in list_data_files output",
        )
        self.assertIn(
            "data_pa.json",
            names,
            msg="data_pa.json should be included in project-root results",
        )

    def test_all_four_sources_present_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            (tmp_path / "scrapes").mkdir()
            _make_json(tmp_path / "scrapes" / "2026-01-01_120000_ohio.json")
            (tmp_path / "custom_data").mkdir()
            _make_csv(tmp_path / "custom_data" / "extra.csv")
            _make_json(tmp_path / "data_pa.json")
            (tmp_path / "data_uploads").mkdir()
            _make_json(tmp_path / "data_uploads" / "upload.json")

            result = etl.list_data_files(tmp_path)

        source_dirs = {f["source_dir"] for f in result}
        self.assertIn("scrapes", source_dirs, msg="scrapes source_dir should be present")
        self.assertIn("custom", source_dirs, msg="custom source_dir should be present")
        self.assertIn("project", source_dirs, msg="project source_dir should be present")
        self.assertIn("uploads", source_dirs, msg="uploads source_dir should be present")
        self.assertEqual(len(result), 4, msg="Should find exactly four files across all sources")


if __name__ == "__main__":
    unittest.main()
