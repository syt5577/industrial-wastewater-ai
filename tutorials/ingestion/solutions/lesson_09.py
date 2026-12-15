"""对照上一次字节哈希判断文件变化的参考解法。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_09 import hash_file, revision_id


def classify_file(path: Path, doc_id: str, previous: dict | None = None) -> tuple[str, dict]:
    if previous is not None and previous["doc_id"] != doc_id:
        raise ValueError("上一份记录的 doc_id 与本次文档不一致")
    file_hash = hash_file(path)
    record = {"doc_id": doc_id, "file_hash": file_hash, "revision_id": revision_id(doc_id, file_hash)}
    if previous is None:
        return "new", record
    if previous["file_hash"] == file_hash:
        return "unchanged", record
    return "modified", record


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        file = Path(folder) / "青禾教学说明.txt"
        file.write_bytes("COD ≤ 120 mg/L\n".encode("utf-8"))
        status, record = classify_file(file, "D_QH01")
        print(status, classify_file(file, "D_QH01", record)[0])
