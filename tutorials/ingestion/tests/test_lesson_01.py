"""验收第 01 课的文档契约、业务日期规则与练习输出。"""

from datetime import date
import unittest

from tutorials.ingestion.examples.lesson_01 import (
    demo_documents,
    is_effective,
    make_document,
)
from tutorials.ingestion.exercises.lesson_01 import check_exercise
from tutorials.ingestion.solutions.lesson_01 import select_documents


class DocumentTests(unittest.TestCase):
    def test_constructor_preserves_evidence_and_explicit_null_fields(self):
        record = make_document("COD ≤ 120 mg/L", doc_id="DEMO-001", title="虚构标准", source_file="demo.txt")
        self.assertEqual(record, {
            "page_content": "COD ≤ 120 mg/L",
            "metadata": {
                "doc_id": "DEMO-001", "document_title": "虚构标准", "source_file": "demo.txt",
                "plant": None, "effective_date": None, "expiry_date": None,
            },
        })

    def test_constructor_rejects_empty_text_and_invalid_calendar_ranges(self):
        base = {"doc_id": "DEMO-001", "title": "虚构标准", "source_file": "demo.txt"}
        with self.assertRaises(ValueError):
            make_document("  ", **base)
        for start in ("20260102", "2026-W01-5", "2026-02-30"):
            with self.subTest(start=start), self.assertRaises(ValueError):
                make_document("教学", effective_date=start, **base)
        with self.assertRaises(ValueError):
            make_document("教学", effective_date="2026-01-02", expiry_date="2026-01-01", **base)

    def test_effective_window_includes_both_boundaries(self):
        single_day = demo_documents()[2]
        self.assertFalse(is_effective(single_day, date(2026, 1, 1)))
        self.assertTrue(is_effective(single_day, date(2026, 1, 2)))
        self.assertFalse(is_effective(single_day, date(2026, 1, 3)))

    def test_reference_uses_the_same_checks_as_the_learner(self):
        check_exercise(select_documents)


if __name__ == "__main__":
    unittest.main()
