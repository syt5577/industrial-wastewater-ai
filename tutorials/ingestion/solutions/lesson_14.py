"""根据教学检索结果生成引用的参考实现。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..examples.lesson_14 import publish_demo, search_current


def top_evidence(root: Path, query: str) -> str | None:
    matches = search_current(root, query, limit=1)
    if not matches:
        return None
    child = matches[0]["record"]
    metadata = child["metadata"]
    return f"{metadata['source_file']} | {metadata['chunk_id']} | {child['page_content']}"


if __name__ == "__main__":
    with TemporaryDirectory(prefix="ingestion-exercise-14-") as directory:
        root = Path(directory)
        publish_demo(root)
        print(top_evidence(root, "COD"))
        print(top_evidence(root, "warranty"))
