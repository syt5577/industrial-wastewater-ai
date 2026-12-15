from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tutorials.ingestion.examples.lesson_13 import demo_rows, publish_snapshot, read_snapshot
from tutorials.ingestion.examples.lesson_14 import (
    publish_demo,
    rrf_rank,
    search_current,
    search_with_formal_functions,
)
from tutorials.ingestion.solutions.lesson_13 import compare_first_child
from tutorials.ingestion.solutions.lesson_14 import top_evidence


class SnapshotTests(unittest.TestCase):
    def test_versions_are_immutable_and_repeatable(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            first_id = publish_snapshot(root, *demo_rows(1))
            second_id = publish_snapshot(root, *demo_rows(2))
            self.assertEqual(publish_snapshot(root, *demo_rows(2)), second_id)
            comparison = compare_first_child(root, first_id)
            self.assertNotEqual(first_id, second_id)
            self.assertEqual(comparison["current_id"], second_id)
            self.assertIn("COD ≤ 150 mg/L", comparison["previous_text"])
            self.assertIn("COD ≤ 120 mg/L", comparison["current_text"])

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
            self.assertIn("COD ≤ 120 mg/L", top_evidence(root, "COD"))
            self.assertIsNone(top_evidence(root, "warranty"))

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
