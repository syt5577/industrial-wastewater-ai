"""参考解答：按文件读取正文并返回独立的问题列表。"""

from pathlib import Path

from tutorials.ingestion.examples.lesson_02 import FIXTURES, scan_files


def read_sources(root: Path) -> tuple[list[dict], list[dict]]:
    records, issues = [], []
    for path in scan_files(root, {".txt"}):
        relative = path.relative_to(root.resolve()).as_posix()
        try:
            text = path.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as error:
            issues.append({"source_relpath": relative, "error": type(error).__name__})
            continue
        records.append({"source_relpath": relative, "text": text})
    return records, issues


if __name__ == "__main__":
    records, issues = read_sources(FIXTURES)
    print(f"成功 {len(records)} 份，失败 {len(issues)} 份")
