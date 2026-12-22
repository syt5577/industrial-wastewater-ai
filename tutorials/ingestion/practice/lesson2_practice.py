import argparse
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
DEMO_BAD_PATH = "制度/01-损坏.txt"
DEMO_LIMIT_PATH = "制度/02-DEMO-001.TXT"
DEMO_NOTE_PATH = "制度/03-备注.txt"
DEMO_LIMIT = "演示数据，不能用于业务决策。COD ≤ 120 mg/L。"
DEMO_NOTE = "适用点位为模拟进水取样点。"


def make_reading_fixture(root: Path) -> None:
    """在练习目录中写入可重复检查的合成文件。"""
    contents = {
        DEMO_BAD_PATH: b"\xff",
        DEMO_LIMIT_PATH: DEMO_LIMIT.encode("utf-8-sig"),
        DEMO_NOTE_PATH: DEMO_NOTE.encode("utf-8"),
        "制度/~$锁.txt": b"",
        "制度/说明.csv": b"",
        ".草稿/旧版.txt": b"",
    }
    for relative, data in contents.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as target:
            target.write(data)


path = r'D:\工作文件\2026工作\四水新三循预提付款工作'
path = Path(path)
print(path.lstat())
print(path.stat())