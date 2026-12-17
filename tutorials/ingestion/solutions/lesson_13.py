"""用本课接口实现版本对比的参考答案。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..examples.lesson_13 import demo_rows, publish_snapshot, read_snapshot


def compare_first_child(root: Path, previous_id: str) -> dict:
    previous = read_snapshot(root, previous_id)
    current = read_snapshot(root)
    previous_children = previous["children"]
    current_children = current["children"]
    return {
        "previous_id": previous["snapshot_id"],
        "current_id": current["snapshot_id"],
        "previous_text": previous_children[0]["page_content"] if previous_children else None,
        "current_text": current_children[0]["page_content"] if current_children else None,
    }


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ingestion-exercise-13-") as directory:
        root = Path(directory)
        old_id = publish_snapshot(root, *demo_rows(1))
        publish_snapshot(root, *demo_rows(2))
        comparison = compare_first_child(root, old_id)
        print(comparison["previous_id"] != comparison["current_id"])
        print(comparison["previous_text"])
        print(comparison["current_text"])
