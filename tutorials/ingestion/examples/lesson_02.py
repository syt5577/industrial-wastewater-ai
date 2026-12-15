"""只读扫描资料目录，输出可打开的绝对路径。"""

import argparse
import os
from pathlib import Path
import stat


FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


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


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="列出目录内可读取的 TXT 文件")
    cli.add_argument("root", nargs="?", type=Path, default=FIXTURES)
    root = cli.parse_args().root
    for source in scan_files(root, {".txt"}):
        print(source.relative_to(root.resolve()).as_posix())
