from pathlib import Path
import tempfile
import unittest

from openpyxl import Workbook

from src.ingest.inventory import discover, hash_file


class InventoryDiscoveryTest(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.raw = Path(self.directory.name) / "raw"
        self.raw.mkdir()

    def write_source(self, path, content="水质标准"):
        source = self.raw / path
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(content, encoding="utf-8")
        return source

    def write_inventory(self, path, entries):
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "File_Inventory"
        worksheet.append(["file_id", "original_name", "relative_path", "sha256", "sensitivity_level"])
        for entry in entries:
            worksheet.append(entry)
        workbook.save(path)
        workbook.close()

    def test_inventory_code_is_namespaced_and_requires_explicit_approval(self):
        source = self.write_source("制度/标准.txt")
        inventory = self.raw / "inventory.xlsx"
        self.write_inventory(inventory, [["F0002", source.name, "制度/标准.txt", hash_file(source), "高"]])

        sources, issues = discover(self.raw, inventory, {}, [], approve_unlisted=True)
        self.assertEqual(issues, [])
        self.assertEqual(len(sources), 1)
        self.assertEqual(sources[0].approval_status, "pending")
        self.assertEqual(sources[0].metadata["inventory_file_id"], "F0002")
        self.assertEqual(sources[0].metadata["inventory_snapshot_id"], hash_file(inventory))
        self.assertNotIn(sources[0].doc_id, {"F0002", "F002"})

        overrides = {"制度\\标准.txt": {"doc_id": "F002", "approval_status": "approved"}}
        sources, issues = discover(self.raw, inventory, overrides, [])
        self.assertEqual(issues, [])
        self.assertEqual(sources[0].doc_id, "F002")
        self.assertEqual(sources[0].approval_status, "approved")

        source.write_text("修改后的水质标准", encoding="utf-8")
        sources, issues = discover(self.raw, inventory, overrides, [])
        self.assertEqual(sources[0].approval_status, "pending")
        self.assertEqual([issue.code for issue in issues], ["INVENTORY_HASH_MISMATCH"])

    def test_unique_rename_preserves_identity_and_requires_current_approval(self):
        source = self.write_source("old.txt")
        record = {
            "doc_id": "F002", "source_relpath": "old.txt", "file_hash": hash_file(source),
            "metadata": {"plant": "牛口峪"}, "approval_status": "approved",
        }
        source.rename(self.raw / "moved.txt")

        sources, issues = discover(self.raw, None, {}, [record])
        self.assertEqual(issues, [])
        self.assertEqual(sources[0].doc_id, "F002")
        self.assertEqual(sources[0].metadata["plant"], "牛口峪")
        self.assertEqual(sources[0].approval_status, "pending")

        self.write_source("second_copy.txt")
        sources, issues = discover(self.raw, None, {}, [record], approve_unlisted=True)
        self.assertTrue(all(source.approval_status == "pending" for source in sources))
        self.assertNotIn("F002", {source.doc_id for source in sources})
        self.assertIn("SOURCE_RENAME_AMBIGUOUS", {issue.code for issue in issues})

    def test_colliding_source_paths_are_excluded_before_hashing(self):
        first = self.write_source("Café/first.txt", "first")
        second = self.write_source("Cafe\u0301/second.txt", "second")
        if first.parent.samefile(second.parent):
            self.skipTest("Filesystem normalizes Unicode names")
        self.write_source("valid.txt")
        self.write_source(".scratch/inside.txt")
        self.write_source("~$locked.txt")

        sources, issues = discover(self.raw, None, {}, [])
        self.assertEqual([source.relative_path for source in sources], ["valid.txt"])
        self.assertEqual([issue.code for issue in issues], ["SOURCE_PATH_COLLISION"])

    def test_links_are_skipped_and_unlisted_opt_in_respects_restrictions(self):
        outside = Path(self.directory.name) / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        try:
            (self.raw / "linked.txt").symlink_to(outside)
        except OSError:
            self.skipTest("Filesystem does not permit creating symlinks")
        self.write_source("allowed.txt", "允许处理")
        self.write_source("restricted.txt", "待审批")
        overrides = {"restricted.txt": {"metadata": {"sensitivity_level": "restricted"}}}

        sources, issues = discover(self.raw, None, overrides, [], approve_unlisted=True)
        self.assertEqual([issue.code for issue in issues], ["SOURCE_LINK_SKIPPED"])
        approvals = {source.relative_path: source.approval_status for source in sources}
        self.assertEqual(approvals, {"allowed.txt": "approved", "restricted.txt": "pending"})

    def test_document_id_collisions_and_bad_configuration_fail_safely(self):
        self.write_source("a.txt")
        self.write_source("b.txt", "different")
        overrides = {
            "a.txt": {"doc_id": "F002", "approval_status": "approved"},
            "b.txt": {"doc_id": "f002", "approval_status": "approved"},
        }
        sources, issues = discover(self.raw, None, overrides, [])
        self.assertEqual(sources, [])
        self.assertEqual([issue.code for issue in issues], ["DOCUMENT_ID_CONFLICT"])

        sources, issues = discover(self.raw, None, {"a.txt": {"approval": "approved"}}, [])
        self.assertEqual(sources, [])
        self.assertEqual([issue.code for issue in issues], ["SOURCE_CONFIGURATION_INVALID"])
