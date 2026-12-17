import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tutorials.ingestion.examples.lesson_07 import SAMPLE_TABLE, chunk_table
from tutorials.ingestion.examples.lesson_08 import PASSAGE, make_parent_child
from tutorials.ingestion.examples.lesson_09 import hash_file, revision_id
from tutorials.ingestion.exercises.lesson_07 import check_exercise as check_table_exercise
from tutorials.ingestion.exercises.lesson_08 import check_exercise as check_context_exercise
from tutorials.ingestion.exercises.lesson_09 import check_exercise as check_identity_exercise
from tutorials.ingestion.solutions.lesson_07 import chunk_table_preserving_groups
from tutorials.ingestion.solutions.lesson_08 import expand_context
from tutorials.ingestion.solutions.lesson_09 import classify_file


class ExerciseContractTests(unittest.TestCase):
    def test_table_exercise_contract(self):
        check_table_exercise(chunk_table_preserving_groups)

    def test_context_exercise_contract(self):
        check_context_exercise(expand_context)

    def test_identity_exercise_contract(self):
        check_identity_exercise(classify_file)


class TableChunkTests(unittest.TestCase):
    def test_repeated_context_and_row_evidence(self):
        first, last = chunk_table(SAMPLE_TABLE, 2)
        self.assertEqual(set(first), {"page_content", "metadata"})
        self.assertIn("COD | ≤ | 120 | mg/L | 常规接收", first["page_content"])
        for chunk in (first, last):
            self.assertIn("指标 | 比较符 | 限值 | 单位 | 适用条件", chunk["page_content"])
            self.assertIn(SAMPLE_TABLE["note"], chunk["page_content"])
            self.assertEqual(chunk["metadata"]["header_row"], 1)
            self.assertEqual(chunk["metadata"]["note_row"], 5)
        self.assertEqual((first["metadata"]["row_start"], first["metadata"]["row_end"]), (2, 3))
        self.assertEqual((last["metadata"]["row_start"], last["metadata"]["row_end"]), (4, 4))

    def test_keep_protected_rows_together(self):
        first, second = chunk_table_preserving_groups(SAMPLE_TABLE, 1, {3})
        self.assertIn("水样", first["page_content"])
        self.assertNotIn("水样", second["page_content"])
        self.assertEqual(first["metadata"]["row_end"], 3)
        with self.assertRaises(ValueError):
            chunk_table_preserving_groups(SAMPLE_TABLE, 1, {2})

    def test_empty_data_and_optional_note(self):
        table = {key: value for key, value in SAMPLE_TABLE.items() if key not in {"note", "note_row"}}
        first = chunk_table(table)[0]
        self.assertNotIn("注：", first["page_content"])
        self.assertIsNone(first["metadata"]["note_row"])
        self.assertEqual(chunk_table({**table, "rows": []}), [])
        with self.assertRaises(ValueError):
            chunk_table(table, 0)


class ParentChildTests(unittest.TestCase):
    def test_ids_are_stable_and_children_link_to_parent(self):
        args = ("D_QH01", "D_QH01@demo", PASSAGE)
        parent, children = make_parent_child(*args, source_file="青禾教学手册.md")
        self.assertEqual((parent, children), make_parent_child(*args, source_file="青禾教学手册.md"))
        self.assertEqual(len({row["metadata"]["chunk_id"] for row in children}), 2)
        for child in children:
            self.assertEqual(child["metadata"]["parent_id"], parent["metadata"]["parent_id"])
        with self.assertRaises(ValueError):
            make_parent_child("D_QH01", "D_QH01@demo", " \n ")

    def test_external_chunks_and_distinct_source_anchors(self):
        first, children = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE, source_anchor="p1", child_texts=[PASSAGE])
        second, _ = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE, source_anchor="p2")
        self.assertNotEqual(first["metadata"]["parent_id"], second["metadata"]["parent_id"])
        self.assertEqual(len(children), 1)
        self.assertEqual(children[0]["page_content"], PASSAGE)

    def test_context_recovers_one_parent_with_two_citations(self):
        parent, hits = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE)
        parent_id = parent["metadata"]["parent_id"]
        parents = {parent_id: parent}
        expanded = expand_context(hits, parents, max_parent_chars=len(PASSAGE))
        self.assertEqual(expanded["parent_ids"], [parent_id])
        self.assertEqual(expanded["parent_texts"], [PASSAGE])
        self.assertEqual(len(expanded["child_ids"]), 2)
        no_budget = expand_context(hits, parents, max_parent_chars=0)
        no_parent = expand_context(hits, {}, max_parent_chars=100)
        self.assertEqual(no_budget, no_parent)
        self.assertEqual(no_budget["child_ids"], expanded["child_ids"])
        self.assertEqual(no_budget["parent_ids"], [])


class FileIdentityTests(unittest.TestCase):
    def test_hash_matches_original_bytes_across_buffer_reads(self):
        content = ("COD ≤ 120 mg/L\n" * 100_000).encode("utf-8")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "青禾教学说明.txt"
            path.write_bytes(content)
            digest = hash_file(path)
        self.assertEqual(digest, hashlib.sha256(content).hexdigest())
        self.assertEqual(revision_id("D_QH01", digest), f"D_QH01@{digest}")
        with self.assertRaises(ValueError):
            revision_id("D_QH01", "invalid")

    def test_new_unchanged_and_modified(self):
        with TemporaryDirectory() as folder:
            original = Path(folder) / "青禾接收说明.txt"
            copy = Path(folder) / "手册副本.txt"
            original.write_bytes("COD ≤ 120 mg/L\n".encode("utf-8"))
            status, record = classify_file(original, "D_QH01")
            self.assertEqual(status, "new")
            copy.write_bytes(original.read_bytes())
            self.assertEqual(classify_file(copy, "D_QH01", record), ("unchanged", record))
            copy.write_bytes(original.read_bytes() + b"New note\n")
            changed_status, changed_record = classify_file(copy, "D_QH01", record)
            self.assertEqual(changed_status, "modified")
            self.assertEqual(record["doc_id"], changed_record["doc_id"])
            self.assertNotEqual(record["revision_id"], changed_record["revision_id"])
            with self.assertRaises(ValueError):
                classify_file(copy, "D_QH02", record)


if __name__ == "__main__":
    unittest.main()
