"""练习为合成值班日志添加 .log 路由。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..examples.lesson_03 import parse_txt
from ..examples.lesson_04 import DEMO_TEXT, PARSERS


def parse_with_logs(path: Path) -> list[dict]:
    # TODO：复制 PARSERS，在新映射中注册 .log 与 parse_txt。
    # TODO：统一扩展名大小写，显式报错后再调用已选中的解析器。
    raise NotImplementedError("完成 .log 路由后再运行")


def check_exercise(implementation) -> None:
    expected = [
        {"kind": "text", "text": "青禾一号厂（合成数据）", "source": {"line_start": 1, "line_end": 1}},
        {"kind": "text", "text": "COD ≤ 120 mg/L（虚构限值）", "source": {"line_start": 3, "line_end": 3}},
    ]
    original = PARSERS.copy()
    with TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ("青禾演练.LOG", "青禾演练.TXT"):
            path = root / name
            path.write_text(DEMO_TEXT, encoding="utf-8")
            assert implementation(path) == expected, "应按原文顺序返回所有正文和来源行号"

        empty = root / "空白.log"
        empty.write_text("\n", encoding="utf-8")
        assert implementation(empty) == [], "空白文件应返回 []"

        cases = {"无扩展名": ValueError, "不支持.bin": ValueError, "缺失.log": FileNotFoundError}
        for name, expected_error in cases.items():
            try:
                implementation(root / name)
            except expected_error:
                pass
            else:
                raise AssertionError(f"{name} 应触发 {expected_error.__name__}")
    assert PARSERS == original, "扩展应使用独立映射"


if __name__ == "__main__":
    check_exercise(parse_with_logs)
    print("第 04 课练习通过")
