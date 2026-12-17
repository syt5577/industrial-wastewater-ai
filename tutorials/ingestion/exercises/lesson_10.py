"""练习：实现增量处理的预检决策。"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tutorials.ingestion.examples.lesson_10 import demo_inputs, processing_key, write_cache


def cache_action(
    cache_dir: Path, file_hash: str, metadata: dict, rules_version: str, *, force: bool = False
) -> str:
    """返回“重新处理”或“复用缓存”，保持磁盘内容原样。"""
    # TODO：先处理强制重跑，再用处理指纹查找缓存。
    # 可以复用示例中的 processing_key() 和 read_cache()。
    raise NotImplementedError("请完成 cache_action")


def check_exercise(decide) -> None:
    """用同一组案例检查学习者实现和参考答案。"""
    file_hash, metadata = demo_inputs()
    key = processing_key(file_hash, metadata, "v1")
    with TemporaryDirectory() as directory:
        cache = Path(directory)
        assert decide(cache, file_hash, metadata, "v1") == "重新处理", "缺失缓存应重新处理"
        assert list(cache.iterdir()) == [], "预检不应创建缓存"

        write_cache(cache, key, {})
        entry = cache / f"{key}.json"
        before = entry.read_bytes()
        assert decide(cache, file_hash, metadata, "v1") == "复用缓存", "空对象也是有效载荷"
        assert decide(cache, file_hash, metadata, "v2") == "重新处理", "规则改变后需要新缓存"
        changed = {**metadata, "plant": "青禾二号厂"}
        assert decide(cache, file_hash, changed, "v1") == "重新处理", "元数据变化也会改变指纹"
        with patch.object(Path, "read_text", side_effect=AssertionError("强制重跑应直接返回决策")):
            assert decide(cache, file_hash, metadata, "v1", force=True) == "重新处理"
        assert list(cache.iterdir()) == [entry] and entry.read_bytes() == before, "预检应保留现有缓存"

        entry.write_bytes(b"{")
        assert decide(cache, file_hash, metadata, "v1") == "重新处理", "无法解析的缓存要重跑"
        assert entry.read_bytes() == b"{", "预检不应直接修复缓存"


if __name__ == "__main__":
    check_exercise(cache_action)
    print("第 10 课练习通过")
