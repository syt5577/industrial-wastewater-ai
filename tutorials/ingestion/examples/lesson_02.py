"""只读扫描资料目录，输出可打开的绝对路径。"""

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


def _skip(path: Path) -> bool:
    if path.name.startswith((".", "~$")):
        return True
    info = path.lstat()
    windows_flags = getattr(info, "st_file_attributes", 0)
    return bool(stat.S_ISLNK(info.st_mode) or windows_flags & (
        stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_REPARSE_POINT
    ))


def _raise_scan_error(error: OSError) -> None:
    raise error


def scan_files(root: Path, suffixes: set[str]) -> list[Path]:
    if _skip(root) or not root.is_dir():
        raise ValueError("扫描根目录必须是可见的普通目录")
    root = root.resolve(strict=True)
    suffixes = {suffix.lower() for suffix in suffixes}
    matched = []
    for directory, subdirs, filenames in os.walk(root, onerror=_raise_scan_error):
        current = Path(directory)
        subdirs[:] = [name for name in subdirs if not _skip(current / name)]
        for name in filenames:
            path = current / name
            if path.suffix.lower() in suffixes and not _skip(path) and path.is_file():
                matched.append(path)
    return sorted(matched, key=lambda path: path.relative_to(root).as_posix())


def _print_candidates(root: Path) -> None:
    for source in scan_files(root, {".txt"}):
        print(source.relative_to(root.resolve()).as_posix())


def _demo() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        make_reading_fixture(root)
        _print_candidates(root)
        sample = root / DEMO_LIMIT_PATH
        print(sample.read_text(encoding="utf-8-sig"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="列出目录内符合筛选规则的 TXT 候选文件")
    cli.add_argument("root", nargs="?", type=Path, default=FIXTURES)
    cli.add_argument("--demo", action="store_true", help="扫描合成资料并读取一份正文")
    options = cli.parse_args()
    if options.demo:
        _demo()
    else:
        _print_candidates(options.root)
