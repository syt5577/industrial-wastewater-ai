from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tutorials.ingestion.examples import lesson_13
from tutorials.ingestion.examples.lesson_13 import demo_rows, publish_snapshot, read_snapshot
from tutorials.ingestion.examples.lesson_14 import (
    publish_demo,
    rrf_rank,
    search_current,
    search_with_formal_functions,
)
from tutorials.ingestion.exercises.lesson_13 import check_exercise as check_snapshot_exercise
from tutorials.ingestion.exercises.lesson_14 import check_exercise as check_retrieval_exercise
from tutorials.ingestion.solutions.lesson_13 import compare_first_child
from tutorials.ingestion.solutions.lesson_14 import top_evidence


class SnapshotTests(unittest.TestCase):
    def test_versions_are_immutable_and_repeatable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first_id = publish_snapshot(root, *demo_rows(1))
            second_id = publish_snapshot(root, *demo_rows(2))
            self.assertEqual(publish_snapshot(root, *demo_rows(2)), second_id)
            previous = read_snapshot(root, first_id)
            current = read_snapshot(root)
            self.assertNotEqual(first_id, second_id)
            self.assertEqual(current["snapshot_id"], second_id)
            self.assertIn("COD ≤ 150 mg/L", previous["children"][0]["page_content"])
            self.assertIn("COD ≤ 120 mg/L", current["children"][0]["page_content"])

    def test_bad_pointer_and_tampered_artifact_are_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            snapshot_id = publish_snapshot(root, *demo_rows())
            child_file = root / "snapshots" / snapshot_id / "child_chunks.jsonl"
            data = child_file.read_bytes().replace(b"120", b"999")
            child_file.write_bytes(data)
            with self.assertRaisesRegex(ValueError, "child_chunks.jsonl"):
                read_snapshot(root)
            (root / "CURRENT").write_text("../outside", encoding="ascii")
            with self.assertRaisesRegex(ValueError, "snapshot_id"):
                read_snapshot(root)

    def test_pointer_publish_failure_keeps_the_previous_release_current(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first = publish_snapshot(root, *demo_rows(1))
            with patch("tutorials.ingestion.examples.lesson_13.os.replace", side_effect=OSError("test failure")):
                with self.assertRaisesRegex(OSError, "test failure"):
                    publish_snapshot(root, *demo_rows(2))
            self.assertEqual(read_snapshot(root)["snapshot_id"], first)
            staged_ids = {path.name for path in (root / "snapshots").iterdir()} - {first}
            self.assertEqual(len(staged_ids), 1)
            with patch.object(Path, "rename", side_effect=AssertionError("重跑应复用已安装快照")):
                next_id = publish_snapshot(root, *demo_rows(2))
            self.assertEqual(staged_ids, {next_id})
            self.assertEqual(read_snapshot(root)["snapshot_id"], next_id)

    def test_reader_pins_one_release_when_current_changes(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            later_id = publish_snapshot(root, *demo_rows(2))
            first_id = publish_snapshot(root, *demo_rows(1))
            read_bytes = lesson_13._read_bytes

            def switch_after_reading_pointer(path):
                data = read_bytes(path)
                if path.name == "CURRENT":
                    path.write_text(later_id + "\n", encoding="ascii")
                return data

            with patch.object(lesson_13, "_read_bytes", side_effect=switch_after_reading_pointer):
                pinned = read_snapshot(root)
            self.assertEqual(pinned["snapshot_id"], first_id)
            self.assertEqual(pinned["parents"][0]["metadata"]["version"], "v1")
            self.assertIn("COD ≤ 150 mg/L", pinned["children"][0]["page_content"])
            self.assertEqual(read_snapshot(root)["snapshot_id"], later_id)

    def test_reference_solution_satisfies_exercise_cases(self):
        check_snapshot_exercise(compare_first_child)


class RetrievalTests(unittest.TestCase):
    def test_rrf_uses_positions_and_explicit_weights(self):
        scored = rrf_rank([["A", "B"], ["B", "C"]], (0.5, 1.0))
        self.assertEqual([row[0] for row in scored], ["B", "C", "A"])
        self.assertAlmostEqual(scored[0][1], 0.5 / 62 + 1.0 / 61)

    def test_current_snapshot_returns_only_current_evidence(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            publish_snapshot(root, *demo_rows(1))
            publish_demo(root)
            hits = search_current(root, "COD")
            self.assertEqual(hits[0]["record"]["metadata"]["chunk_id"], "DEMO-001-C2")
            self.assertIn("COD ≤ 120 mg/L", hits[0]["record"]["page_content"])

    def test_two_lexical_routes_fuse_different_orders(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            publish_demo(root)
            hits = search_current(root, "COD 超限")
            self.assertEqual(
                [hit["record"]["metadata"]["chunk_id"] for hit in hits],
                ["DEMO-001-C2", "DEMO-001-ACTION"],
            )
            self.assertAlmostEqual(hits[0]["score"], 0.5 / 62 + 1.0 / 61)

    def test_duplicate_chunk_id_is_rejected(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            documents, parents, children = demo_rows()
            publish_snapshot(root, documents, parents, [children[0], children[0]])
            with self.assertRaisesRegex(ValueError, "子块 ID 重复"):
                search_current(root, "COD")

    def test_reference_solution_satisfies_exercise_cases(self):
        check_retrieval_exercise(top_evidence)

    @unittest.skipUnless(
        all(find_spec(package) is not None for package in (
            "faiss", "jieba", "rank_bm25", "langchain_community", "langchain_core"
        )),
        "项目的可选检索依赖未安装",
    )
    def test_existing_retrieval_functions_work_with_local_fixture_vectors(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            publish_demo(root)
            hits = search_with_formal_functions(root, "COD")
            self.assertEqual(hits[0]["document"].metadata["chunk_id"], "DEMO-001-C2")


if __name__ == "__main__":
    unittest.main()
