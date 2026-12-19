"""练习：为单文件读取建立清楚的异常边界。"""

from pathlib import Path
from tempfile import TemporaryDirectory


def read_for_ingestion(path: Path, doc_id: str) -> tuple[str | None, list[dict]]:
    """返回正文或结构化问题，字段形状见讲义。"""
    # TODO：严格用 UTF-8 读取，区分读取失败、正文空白、正常读取。
    raise NotImplementedError("请完成 read_for_ingestion")


def check_exercise(read) -> None:
    """用临时文件验证问题结构与正文保留。"""
    doc_id = "DEMO-01"
    read_issue = {"code": "READ_FAILED", "entity_id": doc_id, "severity": "error"}
    empty_issue = {"code": "EMPTY_SOURCE", "entity_id": doc_id, "severity": "error"}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "规程.txt"
        assert read(path, doc_id) == (None, [read_issue]), "不存在的文件应产生 READ_FAILED"
        assert not path.exists(), "读取失败不得创建文件"

        path.write_bytes(b"\xff")
        assert read(path, doc_id) == (None, [read_issue]), "非法 UTF-8 应产生 READ_FAILED"
        assert path.read_bytes() == b"\xff", "读取失败应保留输入字节"

        path.write_bytes(b" \n\t")
        assert read(path, doc_id) == (None, [empty_issue]), "空白正文应产生 EMPTY_SOURCE"

        original = "  青禾一号厂 COD ≤ 120 mg/L。\n"
        path.write_bytes(original.encode("utf-8"))
        assert read(path, doc_id) == (original, []), "成功返回应保留正文边界空白"
        assert path.read_bytes() == original.encode("utf-8"), "读取不得修改原件"


if __name__ == "__main__":
    check_exercise(read_for_ingestion)
    print("第 11 课练习通过")
