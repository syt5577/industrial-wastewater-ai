"""前三课的可重复验收测试。"""

from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tutorials.ingestion.examples.lesson_01 import make_document
from tutorials.ingestion.examples.lesson_02 import scan_files
from tutorials.ingestion.examples.lesson_03 import parse_docx, parse_pdf, parse_txt, parse_xlsx
from tutorials.ingestion.fixtures.build_sources import build_sources
from tutorials.ingestion.solutions.lesson_01 import select_documents
from tutorials.ingestion.solutions.lesson_02 import read_sources
from tutorials.ingestion.solutions.lesson_03 import rows_by_header


class DocumentTests(unittest.TestCase):
    def test_body_and_optional_metadata_are_separate(self):
        document = make_document("COD ≤ 120 mg/L", doc_id="DEMO-001", title="虚构标准", source_file="demo.txt")
        self.assertEqual(document["page_content"], "COD ≤ 120 mg/L")
        self.assertIsNone(document["metadata"]["plant"])
        with self.assertRaises(ValueError):
            make_document("  ", doc_id="DEMO-001", title="虚构标准", source_file="demo.txt")

    def test_date_filter_preserves_input_and_includes_boundaries(self):
        documents = [
            {"metadata": {"plant": "青禾二号厂", "effective_date": "2026-01-01"}},
            {"metadata": {"plant": "青禾一号厂", "effective_date": "2026-01-02", "expiry_date": "2026-01-02"}},
            {"metadata": {"plant": "青禾一号厂", "effective_date": "2026-02-01"}},
            {"metadata": {"plant": "青禾一号厂", "effective_date": "2025-01-01", "expiry_date": "2025-12-31"}},
            {"metadata": {"plant": "青禾一号厂"}},
        ]
        before = deepcopy(documents)
        self.assertEqual(select_documents(documents, "青禾一号厂", "2026-01-02"), [documents[1]])
        self.assertEqual(documents, before)


class FileTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_scan_order_and_readable_paths_with_separate_decode_issue(self):
        folder = self.root / "制度"
        folder.mkdir()
        (folder / "A.TXT").write_bytes("COD ≤ 120 mg/L".encode("utf-8-sig"))
        (folder / "B.txt").write_bytes(b"\xff")
        (folder / "~$lock.txt").touch()
        (folder / ".hidden.txt").touch()
        (folder / "guide.csv").touch()
        paths = scan_files(self.root, {".txt"})
        self.assertEqual([path.name for path in paths], ["A.TXT", "B.txt"])
        self.assertTrue(all(path.is_absolute() for path in paths))

        records, issues = read_sources(self.root)
        self.assertEqual(records, [{"source_relpath": "制度/A.TXT", "text": "COD ≤ 120 mg/L"}])
        self.assertEqual(issues, [{"source_relpath": "制度/B.txt", "error": "UnicodeDecodeError"}])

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

    def test_table_solution_rejects_ambiguous_headers(self):
        block = {"rows": [["指标", "指标"]], "cell_addresses": [["A1", "B1"]], "source": {"sheet": "限值"}}
        with self.assertRaises(ValueError):
            rows_by_header(block)
