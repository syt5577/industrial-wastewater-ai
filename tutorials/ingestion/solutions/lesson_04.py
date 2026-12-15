"""为教学解析器注册合成值班日志。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from ..examples.lesson_03 import parse_txt
from ..examples.lesson_04 import PARSERS


def parse_with_logs(path: Path) -> list[dict]:
    routes = {**PARSERS, ".log": parse_txt}
    suffix = path.suffix.lower()
    parser = routes.get(suffix)
    if parser is None:
        raise ValueError(f"未支持的扩展名 {suffix or '（无扩展名）'}")
    return parser(path)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        path = Path(directory) / "青禾演练.LOG"
        path.write_text("青禾一号厂（合成值班日志）\n", encoding="utf-8")
        blocks = parse_with_logs(path)
        assert blocks[0]["source"] == {"line_start": 1, "line_end": 1}
        print(blocks)
