"""练习：实现增量处理的预检决策。"""

from pathlib import Path


def cache_action(
    cache_dir: Path, file_hash: str, metadata: dict, rules_version: str, *, force: bool = False
) -> str:
    """仅返回“重新处理”或“复用缓存”，保持磁盘内容原样。"""
    # TODO：优先处理 force，再计算指纹并查缓存。
    raise NotImplementedError("请完成缓存状态判断")
