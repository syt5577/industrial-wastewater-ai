"""第 10–11 课示例和参考答案的离线验收。"""

from copy import deepcopy
import hashlib
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tutorials.ingestion.examples.lesson_10 import processing_key, read_cache, write_cache
from tutorials.ingestion.examples.lesson_11 import demo_corpus, log_issues, validate
from tutorials.ingestion.exercises.lesson_10 import check_exercise as check_cache_exercise
from tutorials.ingestion.exercises.lesson_11 import check_exercise as check_read_exercise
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

    def test_cache_solution_passes_learner_checks(self):
        check_cache_exercise(cache_action)


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.documents, self.parents, self.children = demo_corpus("教学示例：COD ≤ 120 mg/L。")

    def test_valid_records_and_nonblank_content(self):
        self.assertEqual(validate(self.documents, self.parents, self.children), [])
        issues = validate(*demo_corpus(" \n "))
        self.assertEqual(issues, [{"code": "EMPTY_CHUNK", "entity_id": "C1", "severity": "error"}])

    def test_empty_and_duplicate_corpora_block_publication(self):
        issues = validate(self.documents, self.parents, self.children * 2)
        self.assertEqual([issue["code"] for issue in issues], ["DUPLICATE_ID"])
        self.assertIn("EMPTY_CORPUS", {issue["code"] for issue in validate([], [], [])})

    def test_parent_links_require_existing_same_version_parent(self):
        wrong_parents = deepcopy(self.parents)
        wrong_parents[0]["metadata"]["revision_id"] = "DEMO-01-v2"
        issues = validate(self.documents, wrong_parents, self.children)
        self.assertTrue({"DOCUMENT_LINK", "PARENT_LINK"}.issubset(issue["code"] for issue in issues))
        issues = validate(self.documents, [], self.children)
        self.assertTrue({"PARENT_LINK", "EMPTY_DOCUMENT"}.issubset(issue["code"] for issue in issues))

    def test_read_solution_passes_learner_checks(self):
        check_read_exercise(read_for_ingestion)

    def test_log_keeps_only_issue_code_and_entity_id(self):
        issues = validate(*demo_corpus(" "))
        logger = logging.getLogger("ingestion-tutorial-tests")
        with self.assertLogs(logger, level="ERROR") as captured:
            log_issues(issues, logger)
        self.assertEqual(captured.output, ["ERROR:ingestion-tutorial-tests:EMPTY_CHUNK C1"])


if __name__ == "__main__":
    unittest.main()
