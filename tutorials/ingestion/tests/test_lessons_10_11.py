"""第 10–11 课示例和参考答案的离线验收。"""

from copy import deepcopy
import hashlib
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tutorials.ingestion.examples.lesson_10 import processing_key, read_cache, write_cache
from tutorials.ingestion.examples.lesson_11 import log_issues, validate
from tutorials.ingestion.solutions.lesson_10 import cache_action
from tutorials.ingestion.solutions.lesson_11 import read_for_ingestion


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        self.file_hash = hashlib.sha256("虚构规程".encode("utf-8")).hexdigest()
        self.metadata = {"doc_id": "DEMO-01", "facility": "青禾一号厂"}

    def test_fingerprint_is_deterministic_and_varies_with_relevant_inputs(self):
        key = processing_key(self.file_hash, self.metadata, "v1")
        reordered = dict(reversed(list(self.metadata.items())))
        self.assertEqual(key, processing_key(self.file_hash, reordered, "v1"))
        self.assertNotEqual(key, processing_key(self.file_hash, self.metadata, "v2"))
        self.assertNotEqual(key, processing_key("0" * 64, self.metadata, "v1"))
        self.assertNotEqual(key, processing_key(self.file_hash, {**self.metadata, "section": "进水"}, "v1"))

    def test_incorrect_cached_body_or_key_is_a_miss(self):
        key = processing_key(self.file_hash, self.metadata, "v1")
        other_key = processing_key(self.file_hash, self.metadata, "v2")
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            self.assertIsNone(read_cache(cache, key))
            payload = {"page_content": "COD ≤ 120 mg/L"}
            write_cache(cache, key, payload)
            self.assertEqual(read_cache(cache, key), payload)
            original = (cache / f"{key}.json").read_text(encoding="utf-8")
            (cache / f"{other_key}.json").write_text(original, encoding="utf-8")
            self.assertIsNone(read_cache(cache, other_key))

            entry = json.loads(original)
            entry["payload"]["page_content"] = "被改动的示例正文"
            (cache / f"{key}.json").write_text(json.dumps(entry), encoding="utf-8")
            self.assertIsNone(read_cache(cache, key))
            (cache / f"{key}.json").write_text("{", encoding="utf-8")
            self.assertIsNone(read_cache(cache, key))

    def test_exercise_has_no_write_side_effects(self):
        key = processing_key(self.file_hash, self.metadata, "v1")
        with TemporaryDirectory() as directory:
            cache = Path(directory)
            self.assertEqual(cache_action(cache, self.file_hash, self.metadata, "v1"), "重新处理")
            self.assertEqual(list(cache.iterdir()), [])
            write_cache(cache, key, {})
            before = (cache / f"{key}.json").read_bytes()
            self.assertEqual(cache_action(cache, self.file_hash, self.metadata, "v1"), "复用缓存")
            self.assertEqual(cache_action(cache, self.file_hash, self.metadata, "v1", force=True), "重新处理")
            self.assertEqual((cache / f"{key}.json").read_bytes(), before)


class QualityTests(unittest.TestCase):
    def setUp(self):
        doc = {"doc_id": "DEMO-01", "revision_id": "DEMO-01-v1"}
        self.document = {"metadata": doc}
        self.parent = {"metadata": {**doc, "parent_id": "P1"}, "page_content": "虚构规程"}
        self.child = {
            "metadata": {**doc, "parent_id": "P1", "chunk_id": "C1"},
            "page_content": "教学示例：COD ≤ 120 mg/L。",
        }

    def test_valid_records_and_nonblank_content(self):
        self.assertEqual(validate([self.document], [self.parent], [self.child]), [])
        invalid = {**self.child, "page_content": " \n "}
        issues = validate([self.document], [self.parent], [invalid])
        self.assertEqual(issues, [{"code": "EMPTY_CHUNK", "entity_id": "C1", "severity": "error"}])

    def test_duplicate_ids_and_bad_parent_version_block_publication(self):
        wrong = deepcopy(self.parent)
        wrong["metadata"]["revision_id"] = "DEMO-01-v2"
        issues = validate([self.document], [wrong], [self.child, self.child])
        self.assertTrue({"DUPLICATE_ID", "DOCUMENT_LINK", "PARENT_LINK"}.issubset(
            issue["code"] for issue in issues
        ))
        self.assertIn("EMPTY_CORPUS", {issue["code"] for issue in validate([], [], [])})

    def test_exercise_returns_safe_issue_and_log(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "规程.txt"
            self.assertEqual(read_for_ingestion(path, "DEMO-01")[1][0]["code"], "READ_FAILED")
            path.write_bytes(b"\xff")
            body, issues = read_for_ingestion(path, "DEMO-01")
            self.assertIsNone(body)
            logger = logging.getLogger("ingestion-tutorial-tests")
            with self.assertLogs(logger, level="ERROR") as captured:
                log_issues(issues, logger)
            self.assertEqual(captured.output, ["ERROR:ingestion-tutorial-tests:READ_FAILED DEMO-01"])
            path.write_text("  ", encoding="utf-8")
            self.assertEqual(read_for_ingestion(path, "DEMO-01")[1][0]["code"], "EMPTY_SOURCE")
            path.write_text("青禾一号厂", encoding="utf-8")
            self.assertEqual(read_for_ingestion(path, "DEMO-01"), ("青禾一号厂", []))


if __name__ == "__main__":
    unittest.main()
