"""练习：为单文件读取建立清楚的异常边界。"""

from pathlib import Path


def read_for_ingestion(path: Path, doc_id: str) -> tuple[str | None, list[dict]]:
    """返回成功正文或问题记录。日志和问题字段避免携带原文。"""
    # TODO：严格用 UTF-8 读取，区分读取失败、正文空白、正常读取。
    raise NotImplementedError("请完成文件读取和问题记录")
