"""第 10 课独立任务参考。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_10 import demo_inputs, processing_key, read_cache, write_cache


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
    file_hash, meta = demo_inputs()
    with TemporaryDirectory() as directory:
        cache = Path(directory)
        print(cache_action(cache, file_hash, meta, "v1"))
        write_cache(cache, processing_key(file_hash, meta, "v1"), {})
        print(cache_action(cache, file_hash, meta, "v1"))
        print(cache_action(cache, file_hash, meta, "v1", force=True))
