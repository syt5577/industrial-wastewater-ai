"""第 02–03 课的可重复验收测试。"""

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tutorials.ingestion.examples.lesson_02 import (
    DEMO_BAD_PATH,
    DEMO_LIMIT_PATH,
    DEMO_NOTE_PATH,
    make_reading_fixture,
    scan_files,
)
from tutorials.ingestion.examples.lesson_03 import parse_docx, parse_pdf, parse_txt, parse_xlsx
from tutorials.ingestion.exercises.lesson_02 import check_exercise as check_reading_exercise
from tutorials.ingestion.exercises.lesson_03 import check_exercise as check_table_exercise
from tutorials.ingestion.fixtures.build_sources import build_sources
from tutorials.ingestion.solutions.lesson_02 import read_sources
from tutorials.ingestion.solutions.lesson_03 import rows_by_header


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_scan_sorts_candidate_paths_and_skips_unrelated_entries(self):
        make_reading_fixture(self.root)
        paths = scan_files(self.root, {".txt"})
        self.assertTrue(all(path.is_absolute() for path in paths))
        self.assertEqual([path.relative_to(self.root.resolve()).as_posix() for path in paths],
                         [DEMO_BAD_PATH, DEMO_LIMIT_PATH, DEMO_NOTE_PATH])

    def test_reading_reference_uses_the_learner_checks(self):
        check_reading_exercise(read_sources)

    def test_scan_skips_symbolic_links(self):
        regular = self.root / "regular.txt"
        regular.touch()
        try:
            (self.root / "linked.txt").symlink_to(regular)
        except (NotImplementedError, OSError):
            self.skipTest("当前系统未授予创建符号链接的权限")
        self.assertEqual([path.name for path in scan_files(self.root, {".txt"})], ["regular.txt"])

    def test_txt_has_source_lines_and_keeps_symbols(self):
        sample, = build_sources(self.root, ["txt"])
        blocks = parse_txt(sample)
        self.assertEqual(len(blocks), 3)
        self.assertIn("COD ≤ 120 mg/L", blocks[1]["text"])
        self.assertEqual(blocks[1]["source"], {"line_start": 4, "line_end": 5})

    def test_txt_finishes_last_paragraph_without_terminal_blank_line(self):
        sample = self.root / "demo.txt"
        sample.write_text("演示文本。\n\nCOD ≤ 120 mg/L。", encoding="utf-8")
        self.assertEqual(parse_txt(sample)[-1], {
            "kind": "text", "text": "COD ≤ 120 mg/L。", "source": {"line_start": 3, "line_end": 3},
        })

    @unittest.skipUnless(find_spec("docx"), "需要 python-docx")
    def test_docx_preserves_order_heading_and_table(self):
        sample, = build_sources(self.root, ["docx"])
        blocks = parse_docx(sample)
        self.assertEqual([block["kind"] for block in blocks], ["heading", "text", "table", "text"])
        self.assertEqual(blocks[2]["source"], {"block": 3, "table": 1})
        self.assertEqual(blocks[2]["rows"][1], ["COD", "≤ 120", "mg/L"])
        self.assertEqual(blocks[2]["heading_path"], ["青禾一号厂模拟进水限值"])

    @unittest.skipUnless(find_spec("pdfplumber"), "需要 pdfplumber")
    def test_pdf_distinguishes_native_text_and_page_requiring_review(self):
        sample, = build_sources(self.root, ["pdf"])
        blocks = parse_pdf(sample)
        self.assertEqual([block["kind"] for block in blocks], ["text", "needs_review"])
        self.assertEqual([block["source"]["page"] for block in blocks], [1, 2])
        self.assertIn("COD <= 120 mg/L", blocks[0]["text"])
        sample, = build_sources(self.root / "single", ["pdf"], single_page_pdf=True)
        self.assertEqual(len(parse_pdf(sample)), 1)

    @unittest.skipUnless(find_spec("openpyxl"), "需要 openpyxl")
    def test_workbook_keeps_sheet_and_cell_provenance(self):
        sample, = build_sources(self.root, ["xlsx"])
        block, = parse_xlsx(sample)
        self.assertEqual(block["source"], {"sheet": "限值", "range": "A1:C2"})
        row, = rows_by_header(block)
        self.assertEqual(row["cells"]["限值"], {"value": "≤ 120", "address": "B2"})

    def test_table_reference_uses_the_learner_checks(self):
        check_table_exercise(rows_by_header)
