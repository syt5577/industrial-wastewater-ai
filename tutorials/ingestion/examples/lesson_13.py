"""用标准库发布并验证不可变的教学快照。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory


SCHEMA_VERSION = 1
FILES = {
    "documents": "documents.jsonl",
    "parents": "parent_chunks.jsonl",
    "children": "child_chunks.jsonl",
}
SHA256 = re.compile(r"[0-9a-f]{64}")


def _json_bytes(value) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _release_id(files: dict) -> str:
    return _digest(_json_bytes({"schema_version": SCHEMA_VERSION, "files": files}))


def _read_bytes(path: Path) -> bytes:
    if path.is_symlink():
        raise ValueError(f"拒绝快照符号链接 {path.name}")
    return path.read_bytes()


def read_snapshot(root: Path, snapshot_id: str | None = None) -> dict:
    """固定历史编号或当前编号，返回该代编号和三个已校验的记录列表。"""
    root = Path(root).resolve()
    if snapshot_id is None:
        snapshot_id = _read_bytes(root / "CURRENT").decode("ascii").strip()
    if not isinstance(snapshot_id, str) or not SHA256.fullmatch(snapshot_id):
        raise ValueError("无效的 snapshot_id")

    directory = root / "snapshots" / snapshot_id
    if directory.resolve() != directory:
        raise ValueError("快照目录不允许重定向")
    manifest = json.loads(_read_bytes(directory / "manifest.json"))
    if (
        not isinstance(manifest, dict)
        or manifest.get("schema_version") != SCHEMA_VERSION
        or manifest.get("snapshot_id") != snapshot_id
        or not isinstance(manifest.get("files"), dict)
        or set(manifest["files"]) != set(FILES.values())
        or _release_id(manifest["files"]) != snapshot_id
    ):
        raise ValueError("快照清单与目录或版本不匹配")

    result = {"snapshot_id": snapshot_id}
    for key, filename in FILES.items():
        data = _read_bytes(directory / filename)
        lines = data.splitlines()
        if manifest["files"][filename] != {"sha256": _digest(data), "records": len(lines)}:
            raise ValueError(f"{filename} 校验失败")
        records = [json.loads(line) for line in lines]
        if any(not isinstance(record, dict) for record in records):
            raise ValueError(f"{filename} 应每行包含一个 JSON 对象")
        result[key] = records
    return result


def _write_bytes(path: Path, data: bytes) -> None:
    with path.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def publish_snapshot(
    root: Path, documents: list[dict], parents: list[dict], children: list[dict]
) -> str:
    """发布上游已校验的三组记录，返回写入 CURRENT 的快照编号。"""
    grouped = dict(zip(FILES.values(), (documents, parents, children), strict=True))
    if any(not isinstance(record, dict) for records in grouped.values() for record in records):
        raise ValueError("发布记录必须是 JSON 对象")
    payloads = {
        filename: b"".join(_json_bytes(record) + b"\n" for record in records)
        for filename, records in grouped.items()
    }
    files = {
        filename: {"sha256": _digest(data), "records": len(grouped[filename])}
        for filename, data in payloads.items()
    }
    snapshot_id = _release_id(files)
    manifest = {"schema_version": SCHEMA_VERSION, "snapshot_id": snapshot_id, "files": files}

    root = Path(root).resolve()
    releases = root / "snapshots"
    releases.mkdir(parents=True, exist_ok=True)
    if releases.is_symlink():
        raise ValueError("快照存放目录禁止使用符号链接")
    target = releases / snapshot_id
    with TemporaryDirectory(prefix=".publish-", dir=root) as temporary:
        stage = Path(temporary)
        if target.exists() or target.is_symlink():
            read_snapshot(root, snapshot_id)
        else:
            ready = stage / "release"
            ready.mkdir()
            for filename, data in payloads.items():
                _write_bytes(ready / filename, data)
            _write_bytes(ready / "manifest.json", _json_bytes(manifest) + b"\n")
            ready.rename(target)
        pointer_bytes = (snapshot_id + "\n").encode("ascii")
        current = root / "CURRENT"
        if not current.exists() or _read_bytes(current) != pointer_bytes:
            pointer = stage / "CURRENT"
            _write_bytes(pointer, pointer_bytes)
            os.replace(pointer, current)
    return snapshot_id


def demo_rows(revision: int = 2) -> tuple[list[dict], list[dict], list[dict]]:
    limit = {1: 150, 2: 120}[revision]
    meta = {
        "doc_id": "DEMO-001",
        "version": f"v{revision}",
        "plant": "青禾一号厂",
        "source_file": "青禾一号厂-水质接收标准.txt",
    }
    parent_meta = {**meta, "parent_id": f"DEMO-001-P{revision}"}
    documents = [{"metadata": meta}]
    parents = [{
        "page_content": f"青禾一号厂水质接收标准\nCOD ≤ {limit} mg/L。超限时联系值班工程师。",
        "metadata": parent_meta,
    }]
    children = [{
        "page_content": f"青禾一号厂 COD ≤ {limit} mg/L。",
        "metadata": {**parent_meta, "chunk_id": f"DEMO-001-C{revision}", "section": "水质接收标准"},
    }]
    return documents, parents, children


def run_demo(root: Path) -> None:
    first = publish_snapshot(root, *demo_rows(1))
    current = publish_snapshot(root, *demo_rows(2))
    repeated = publish_snapshot(root, *demo_rows(2))
    print(f"旧版证据 {read_snapshot(root, first)['children'][0]['page_content']}")
    print(f"当前证据 {read_snapshot(root)['children'][0]['page_content']}")
    print(f"相同输入复用快照 {current == repeated}")


def main() -> None:
    parser = argparse.ArgumentParser(description="发布两份仅包含虚构数据的教学快照")
    parser.add_argument("--root", type=Path, help="教学输出目录，省略时使用临时目录")
    args = parser.parse_args()
    if args.root is None:
        with TemporaryDirectory(prefix="ingestion-lesson-13-") as directory:
            run_demo(Path(directory))
    else:
        run_demo(args.root)


if __name__ == "__main__":
    main()
