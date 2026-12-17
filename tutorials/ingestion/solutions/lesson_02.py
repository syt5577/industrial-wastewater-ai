"""参考解答：按文件读取正文并返回独立的问题列表。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_02 import make_reading_fixture, scan_files


def read_sources(root: Path) -> tuple[list[dict], list[dict]]:
    records, issues = [], []
    paths = scan_files(root, {".txt"})
    root = root.resolve()
    for path in paths:
        relative = path.relative_to(root).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            issues.append({"source_relpath": relative, "error": type(error).__name__})
            continue
        records.append({"source_relpath": relative, "text": text})
    return records, issues


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        make_reading_fixture(root)
        print(json.dumps(read_sources(root), ensure_ascii=False, indent=2))
