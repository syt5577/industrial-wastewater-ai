"""练习为合成值班日志添加 .log 路由。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..examples.lesson_03 import parse_txt
from ..examples.lesson_04 import PARSERS


def parse_with_logs(path: Path) -> list[dict]:
    # TODO：复制 PARSERS，在新映射中注册 .log 与 parse_txt。
    # TODO：统一扩展名大小写，显式报错后再调用已选中的解析器。
    raise NotImplementedError("完成 .log 路由后再运行")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "青禾演练.LOG"
        path.write_text("青禾一号厂（合成值班日志）\n", encoding="utf-8")
        blocks = parse_with_logs(path)
        assert blocks[0]["source"] == {"line_start": 1, "line_end": 1}
        print(blocks)
