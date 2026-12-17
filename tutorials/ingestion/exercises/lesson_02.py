"""练习：读取 UTF-8 TXT，同时保留每份文件的来源和失败原因。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tutorials.ingestion.examples.lesson_02 import (
    DEMO_BAD_PATH,
    DEMO_LIMIT,
    DEMO_LIMIT_PATH,
    DEMO_NOTE,
    DEMO_NOTE_PATH,
    make_reading_fixture,
    scan_files,
)


def read_sources(root: Path) -> tuple[list[dict], list[dict]]:
    """读取候选 TXT，按扫描顺序分别记录正文与读取问题。"""
    # TODO：准备两个列表，通过已导入的 scan_files 遍历 TXT 候选。
    # TODO：得到每份文件的相对路径，再决定读取成功和失败分别写到哪个列表。
    # TODO：完成后返回两个列表，按讲义处理 bom、坏编码和空目录。
    raise NotImplementedError("请完成 read_sources")


def check_exercise(implementation) -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        make_reading_fixture(root)
        original = (root / DEMO_LIMIT_PATH).read_bytes()

        records, issues = implementation(root)
        assert records == [
            {"source_relpath": DEMO_LIMIT_PATH, "text": DEMO_LIMIT},
            {"source_relpath": DEMO_NOTE_PATH, "text": DEMO_NOTE},
        ], "首个文件失败后应继续读取后面的两份文件，保持路径和顺序"
        assert issues == [
            {"source_relpath": DEMO_BAD_PATH, "error": "UnicodeDecodeError"},
        ], "坏编码应记录一条带相对路径的问题"
        assert (root / DEMO_LIMIT_PATH).read_bytes() == original, "读取后原始字节应保持一致"

        read_text = Path.read_text

        def read_with_unavailable_file(path, *args, **kwargs):
            if path.name == Path(DEMO_LIMIT_PATH).name:
                raise PermissionError("模拟文件暂不可读")
            return read_text(path, *args, **kwargs)

        with patch.object(Path, "read_text", read_with_unavailable_file):
            records, issues = implementation(root)
        assert records == [{"source_relpath": DEMO_NOTE_PATH, "text": DEMO_NOTE}]
        assert issues == [
            {"source_relpath": DEMO_BAD_PATH, "error": "UnicodeDecodeError"},
            {"source_relpath": DEMO_LIMIT_PATH, "error": "PermissionError"},
        ], "文件打开失败也应记录实际异常类名，并继续读取下一份"

        empty_root = root / "空目录"
        empty_root.mkdir()
        assert implementation(empty_root) == ([], []), "空目录应产生两个空列表"


if __name__ == "__main__":
    check_exercise(read_sources)
    print("第 02 课练习通过")
