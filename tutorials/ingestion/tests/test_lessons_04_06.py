from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tutorials.ingestion.examples.lesson_04 import PARSERS, parse
from tutorials.ingestion.examples.lesson_05 import normalize_metadata, normalize_text
from tutorials.ingestion.examples.lesson_06 import DEMO_TEXT, chunk_text
from tutorials.ingestion.exercises.lesson_04 import check_exercise as check_dispatch
from tutorials.ingestion.exercises.lesson_05 import check_exercise as check_normalization
from tutorials.ingestion.exercises.lesson_06 import check_exercise as check_slicing
from tutorials.ingestion.solutions.lesson_04 import parse_with_logs
from tutorials.ingestion.solutions.lesson_05 import prepare_record
from tutorials.ingestion.solutions.lesson_06 import split_fixed, whole_clause_exists


class DispatcherTests(TestCase):
    def test_dispatch_handles_uppercase_and_preserves_line_spans(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "青禾.TXT"
            path.write_text("青禾一号厂（合成）\n\nCOD ≤ 120 mg/L（虚构）", encoding="utf-8")
            blocks = parse(path)

        self.assertEqual(blocks[1], {
            "kind": "text", "text": "COD ≤ 120 mg/L（虚构）", "source": {"line_start": 3, "line_end": 3},
        })

    def test_optional_route_calls_only_selected_parser(self):
        path = Path("青禾.PDF")
        blocks = [{"kind": "text", "text": "合成文本", "source": {"page": 1}}]
        parser = Mock(return_value=blocks)
        with patch.dict(PARSERS, {".pdf": parser}):
            self.assertIs(parse(path), blocks)
        parser.assert_called_once_with(path)

    def test_log_solution_passes_learner_checks(self):
        check_dispatch(parse_with_logs)

    def test_example_distinguishes_empty_unknown_and_read_errors(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            empty = root / "空白.txt"
            empty.write_text("\n", encoding="utf-8")
            self.assertEqual(parse(empty), [])
            with self.assertRaisesRegex(ValueError, r"\.bin"):
                parse(root / "不支持.bin")
            with self.assertRaises(FileNotFoundError):
                parse(root / "缺失.txt")


class NormalizationTests(TestCase):
    def test_normalization_keeps_symbols_units_ranges_and_decimal_format(self):
        value = " 0.10 mg/L\r\nCOD ≤ 120 mg/L\r\npH 6–9\r回流比 0.10% "
        expected = " 0.10 mg/L\nCOD ≤ 120 mg/L\npH 6–9\n回流比 0.10% "
        self.assertEqual(normalize_text(value), expected)
        self.assertEqual(normalize_text(expected), expected)

    def test_explicit_date_validation_and_null_defaults(self):
        self.assertEqual(normalize_metadata({})["version"], None)
        self.assertEqual(normalize_metadata({"effective_date": "2026-01-15"})["effective_date"], "2026-01-15")
        for value in ("20260201", "2026-02-30", False):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_metadata({"effective_date": value})

    def test_prepare_record_solution_passes_learner_checks(self):
        check_normalization(prepare_record)


class ChunkingTests(TestCase):
    def test_slicing_solution_passes_learner_checks(self):
        check_slicing(split_fixed, whole_clause_exists)

    def test_fixed_baseline_and_technical_clause(self):
        parts = chunk_text(DEMO_TEXT, "fixed", size=16)
        self.assertEqual("".join(parts), DEMO_TEXT)
        self.assertTrue(all(len(part) <= 16 for part in parts))
        self.assertFalse(whole_clause_exists(parts, "COD ≤ 120 mg/L"))

    def test_structural_strategies_keep_technical_clause(self):
        sections = chunk_text(DEMO_TEXT)
        self.assertEqual(len(sections), 2)
        self.assertTrue(sections[0].startswith("# 接收检查\n"))
        self.assertTrue(whole_clause_exists(sections, "COD ≤ 120 mg/L"))
        self.assertTrue(whole_clause_exists(chunk_text(DEMO_TEXT, "paragraph"), "COD ≤ 120 mg/L"))
        self.assertEqual(chunk_text("首段\n \n末段"), ["首段", "末段"])

    def test_section_keeps_scope_with_its_clause_and_the_document_edges(self):
        text = "虚构说明\n# 接收检查\n按混合水样判断。\n\nCOD ≤ 120 mg/L。\n# 归档\n留存演练记录。"
        sections = chunk_text(text, "section")
        self.assertEqual(sections[0], "虚构说明")
        self.assertEqual(sections[-1], "# 归档\n留存演练记录。")
        evidence = "按混合水样判断。\n\nCOD ≤ 120 mg/L。"
        self.assertTrue(whole_clause_exists(sections, evidence))
        self.assertFalse(whole_clause_exists(chunk_text(text, "paragraph"), evidence))

    def test_blank_text_and_invalid_strategy(self):
        self.assertEqual(chunk_text(" \r\n "), [])
        with self.assertRaises(ValueError):
            chunk_text(DEMO_TEXT, "unknown")
        with self.assertRaises(ValueError):
            chunk_text(DEMO_TEXT, "fixed", size=0)
        with self.assertRaises(ValueError):
            whole_clause_exists([], " ")
