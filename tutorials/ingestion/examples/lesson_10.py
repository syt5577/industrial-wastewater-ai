"""用可复现的处理指纹查找文件缓存。"""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory


DEMO_TEXT = "教学示例：青禾一号厂 COD ≤ 120 mg/L。"


def _json_bytes(value: dict) -> bytes:
    options = {"ensure_ascii": False, "sort_keys": True, "allow_nan": False}
    return json.dumps(value, **options).encode("utf-8")


def _digest(value: dict) -> str:
    return hashlib.sha256(_json_bytes(value)).hexdigest()


def processing_key(file_hash: str, metadata: dict, rules_version: str) -> str:
    return _digest({"file_hash": file_hash, "metadata": metadata, "rules_version": rules_version})


def read_cache(cache_dir: Path, key: str) -> dict | None:
    try:
        entry = json.loads((cache_dir / f"{key}.json").read_text(encoding="utf-8"))
    except (FileNotFoundError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(entry, dict) or entry.get("key") != key:
        return None
    payload = entry.get("payload")
    if not isinstance(payload, dict):
        return None
    try:
        if entry.get("payload_sha256") == _digest(payload):
            return payload
    except (TypeError, ValueError):
        return None
    return None


def write_cache(cache_dir: Path, key: str, payload: dict) -> None:
    entry = {"key": key, "payload_sha256": _digest(payload), "payload": payload}
    cache_dir.mkdir(parents=True, exist_ok=True)
    # 临时文件与目标放在同一文件系统，写完关闭后再替换。
    with TemporaryDirectory(dir=cache_dir) as staged_dir:
        staged = Path(staged_dir) / "entry.json"
        staged.write_bytes(_json_bytes(entry))
        staged.replace(cache_dir / f"{key}.json")


def demo_inputs() -> tuple[str, dict]:
    file_hash = hashlib.sha256(DEMO_TEXT.encode("utf-8")).hexdigest()
    metadata = {"doc_id": "DEMO-01", "source_relpath": "教学规程.txt"}
    return file_hash, metadata


def demo() -> None:
    file_hash, metadata = demo_inputs()
    with TemporaryDirectory() as directory:
        cache = Path(directory)
        for rules in ("v1", "v1", "v2"):
            key = processing_key(file_hash, metadata, rules)
            cached = read_cache(cache, key)
            if cached is None:
                write_cache(cache, key, {"page_content": DEMO_TEXT})
                print(rules, "重新处理")
            else:
                print(rules, "命中缓存")


if __name__ == "__main__":
    demo()
