"""第 10 课独立任务参考。"""

import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_10 import processing_key, read_cache, write_cache


def cache_action(
    cache_dir: Path, file_hash: str, metadata: dict, rules_version: str, *, force: bool = False
) -> str:
    if force:
        return "重新处理"
    key = processing_key(file_hash, metadata, rules_version)
    if read_cache(cache_dir, key) is None:
        return "重新处理"
    return "复用缓存"


if __name__ == "__main__":
    file_hash = hashlib.sha256("虚构规程".encode("utf-8")).hexdigest()
    meta = {"doc_id": "DEMO-01"}
    with TemporaryDirectory() as directory:
        cache = Path(directory)
        assert cache_action(cache, file_hash, meta, "v1") == "重新处理"
        write_cache(cache, processing_key(file_hash, meta, "v1"), {})
        assert cache_action(cache, file_hash, meta, "v1") == "复用缓存"
        assert cache_action(cache, file_hash, meta, "v1", force=True) == "重新处理"
    print("通过：缺失、命中和强制处理")
