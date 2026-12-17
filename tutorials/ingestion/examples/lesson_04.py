"""按扩展名找到对应的教学解析器。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .lesson_03 import parse_docx, parse_pdf, parse_txt, parse_xlsx


PARSERS = {
    ".txt": parse_txt,
    ".docx": parse_docx,
    ".xlsx": parse_xlsx,
    ".pdf": parse_pdf,
}
DEMO_TEXT = "青禾一号厂（合成数据）\n\nCOD ≤ 120 mg/L（虚构限值）\n"


def parse(path: Path) -> list[dict]:
    suffix = path.suffix.lower()
    parser = PARSERS.get(suffix)
    if parser is None:
        raise ValueError(f"未支持的扩展名 {suffix or '（无扩展名）'}")
    return parser(path)


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        root = Path(directory)
        path = root / "青禾接收演示.TXT"
        path.write_text(DEMO_TEXT, encoding="utf-8")
        print(json.dumps(parse(path), ensure_ascii=False, indent=2))

        empty = root / "空白.txt"
        empty.write_text("\n", encoding="utf-8")
        print(f"空白.txt 返回 {parse(empty)}")
        for name in ("不支持.bin", "缺失.txt"):
            try:
                parse(root / name)
            except (ValueError, FileNotFoundError) as error:
                print(f"{name} 触发 {type(error).__name__}")
