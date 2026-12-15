"""练习 09：对照上一份记录判断文件变化。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_09 import hash_file, revision_id


def classify_file(path: Path, doc_id: str, previous: dict | None = None) -> tuple[str, dict]:
    # 先检查上一份记录的 doc_id 是否匹配本次业务文档。
    # 返回状态和包含 doc_id、file_hash、revision_id 的本次记录。
    raise NotImplementedError("请补全内容版本比较")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        file = Path(folder) / "青禾教学说明.txt"
        file.write_bytes("COD ≤ 120 mg/L\n".encode("utf-8"))
        status, record = classify_file(file, "D_QH01")
        print(status, classify_file(file, "D_QH01", record)[0])
