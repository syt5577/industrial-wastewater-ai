"""验证教学管道的可重跑性、版本回查、来源和发布失败边界。"""

from importlib.util import find_spec
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tutorials.ingestion.capstone import FIXTURES, _prepare, build
from tutorials.ingestion.examples.lesson_13 import read_snapshot
from tutorials.ingestion.examples.lesson_14 import search_current
from tutorials.ingestion.fixtures.build_sources import build_sources
from tutorials.ingestion.solutions.lesson_12 import prepare_release


class CapstoneTests(unittest.TestCase):
    def test_lesson_12_batch_names_failing_source(self):
        good = prepare_release([("有效.txt", "  有效演练记录。  ")])
        self.assertEqual(good[0]["text"], "有效演练记录。")
        with self.assertRaisesRegex(ValueError, "空白.txt"):
            prepare_release([("有效.txt", "演练记录"), ("空白.txt", " ")])

    def test_publish_reuse_revise_and_hold_on_failure(self):
        with TemporaryDirectory() as directory:
            raw = Path(directory) / "raw"
            output = Path(directory) / "release"
            copytree(FIXTURES, raw)
            registry = {"接收规程.txt": "DEMO-ACCEPTANCE"}
            acceptance = raw / "接收规程.txt"
            original = acceptance.read_bytes()

            first = build(raw, output, registered_ids=registry)
            self.assertEqual(first["issues"], [])
            self.assertEqual(first["processed"], 2)
            repeated = build(raw, output, registered_ids=registry)
            self.assertEqual(repeated["skipped"], 2)
            self.assertEqual(first["snapshot_id"], repeated["snapshot_id"])
            self.assertEqual(acceptance.read_bytes(), original)

            old_hit = search_current(output, "COD")[0]["record"]
            self.assertEqual(old_hit["metadata"]["doc_id"], "DEMO-ACCEPTANCE")
            self.assertIn("line_start", old_hit["metadata"]["source"])
            self.assertIn("≤ 120 mg/L", old_hit["page_content"])
            acceptance.write_bytes(original.replace(b"120 mg/L", b"125 mg/L"))
            new = build(raw, output, registered_ids=registry)
            self.assertEqual((new["processed"], new["skipped"]), (1, 1))
            self.assertNotEqual(first["snapshot_id"], new["snapshot_id"])
            new_hit = search_current(output, "COD")[0]["record"]
            self.assertEqual(new_hit["metadata"]["doc_id"], old_hit["metadata"]["doc_id"])
            self.assertNotEqual(new_hit["metadata"]["revision_id"], old_hit["metadata"]["revision_id"])
            self.assertIn(old_hit, read_snapshot(output, first["snapshot_id"])["children"])

            (raw / "空.txt").write_text("", encoding="utf-8")
            failed = build(raw, output, registered_ids=registry)
            self.assertIsNone(failed["snapshot_id"])
            self.assertEqual(failed["issues"][0]["path"], "空.txt")
            self.assertEqual(read_snapshot(output)["snapshot_id"], new["snapshot_id"])

    def test_missing_raw_and_nested_output_are_rejected(self):
        with TemporaryDirectory() as directory:
            raw = Path(directory)
            with self.assertRaisesRegex(ValueError, "独立目录"):
                build(raw, raw / "nested")
            with self.assertRaises(FileNotFoundError):
                build(raw / "missing", raw / "output")

    def test_parser_exception_is_reported_before_publication(self):
        class MalformedFixtureError(Exception):
            pass

        with TemporaryDirectory() as directory:
            raw = Path(directory) / "raw"
            output = Path(directory) / "release"
            raw.mkdir()
            (raw / "合成损坏文档.pdf").write_bytes(b"malformed fixture")
            with patch("tutorials.ingestion.capstone.parse", side_effect=MalformedFixtureError):
                result = build(raw, output)
            self.assertIn("MalformedFixtureError", result["issues"][0]["message"])
            self.assertEqual(result["issues"][0]["path"], "合成损坏文档.pdf")
            self.assertFalse((output / "CURRENT").exists())

    def test_broken_parent_link_blocks_publisher(self):
        def prepare_with_broken_link(path, metadata):
            payload = _prepare(path, metadata)
            payload["children"][0]["metadata"]["parent_id"] = "P-MISSING"
            return payload

        with TemporaryDirectory() as directory:
            raw, output = Path(directory) / "raw", Path(directory) / "release"
            copytree(FIXTURES, raw)
            first = build(raw, output)
            self.assertIsNotNone(first["snapshot_id"])
            with patch("tutorials.ingestion.capstone._prepare", side_effect=prepare_with_broken_link):
                result = build(raw, output, rules_version="inject-broken-link")
            self.assertIn("PARENT_LINK", [issue["code"] for issue in result["issues"]])
            self.assertIsNone(result["snapshot_id"])
            self.assertEqual(read_snapshot(output)["snapshot_id"], first["snapshot_id"])

    @unittest.skipUnless(
        all(find_spec(name) for name in ("docx", "openpyxl", "pdfplumber")),
        "四格式测试需要解析依赖",
    )
    def test_four_formats_and_table_locator(self):
        with TemporaryDirectory() as directory:
            raw = Path(directory) / "raw"
            output = Path(directory) / "release"
            build_sources(raw, ["txt", "docx", "xlsx", "pdf"], single_page_pdf=True)
            result = build(raw, output)
            self.assertEqual(result["issues"], [])
            self.assertEqual(result["processed"], 4)
            children = read_snapshot(output)["children"]
            candidates = [row for row in children if row["metadata"]["source_file"].endswith(".xlsx")]
            self.assertTrue(candidates)
            xlsx = candidates[0]
            self.assertEqual(xlsx["metadata"]["source"]["row_start"], 2)
            self.assertIn("指标 | 限值 | 单位", xlsx["page_content"])
            self.assertIn("COD | ≤ 120 | mg/L", xlsx["page_content"])
            self.assertTrue(any(row["metadata"]["source"].get("page") == 1 for row in children))


if __name__ == "__main__":
    unittest.main()
