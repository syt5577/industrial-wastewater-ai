"""练习 09：对照上一份记录判断文件变化。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_09 import hash_file, revision_id


def classify_file(path: Path, doc_id: str, previous: dict | None = None) -> tuple[str, dict]:
    # 先检查上一份记录的 doc_id 是否匹配本次业务文档。
    # 返回状态和包含 doc_id、file_hash、revision_id 的本次记录。
    raise NotImplementedError("请补全内容版本比较")


def check_exercise(classify) -> None:
    """同时验证三种状态、旧记录保留和业务身份隔离。"""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        original = root / "青禾教学说明.txt"
        copy = root / "同字节副本.txt"
        revised = root / "青禾教学说明修订版.txt"
        contents = "COD ≤ 120 mg/L\n".encode("utf-8")
        original.write_bytes(contents)
        copy.write_bytes(contents)
        revised.write_bytes(contents + "补充复核记录。\n".encode("utf-8"))
        digest = hash_file(original)
        baseline = {"doc_id": "D_QH01", "file_hash": digest, "revision_id": revision_id("D_QH01", digest)}

        status, before = classify(original, "D_QH01")
        assert (status, before) == ("new", baseline), "首次观察应返回 new 和完整身份记录"
        assert classify(copy, "D_QH01", before) == ("unchanged", baseline), "同一业务文档的同字节副本应保持版本"

        status, after = classify(revised, "D_QH01", before)
        revised_digest = hash_file(revised)
        assert status == "modified", "修订原件应返回 modified"
        assert after == {
            "doc_id": "D_QH01",
            "file_hash": revised_digest,
            "revision_id": revision_id("D_QH01", revised_digest),
        }, "只更新该文档的内容标识"
        assert before == baseline and original.read_bytes() == contents, "比较应保留旧记录和原件"

        _, other = classify(copy, "D_QH02")
        assert other["file_hash"] == digest and other["revision_id"] != baseline["revision_id"]
        try:
            classify(copy, "D_QH02", before)
        except ValueError:
            pass
        else:
            raise AssertionError("上一份记录属于另一业务文档，应触发 ValueError")


if __name__ == "__main__":
    check_exercise(classify_file)
    print("第 09 课练习通过")
