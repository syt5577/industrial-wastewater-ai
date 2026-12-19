"""练习：把首条命中格式化成可追溯的引用。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_14 import publish_demo


def top_evidence(root: Path, query: str) -> str | None:
    """返回 'source_file | chunk_id | page_content'，未命中时返回 None。"""
    # TODO：复用 search_current 取得首条命中，按讲义顺序拼接三个字段。
    # 没有命中时返回 None，保留正文的比较符、数值和单位。
    raise NotImplementedError("请先完成 top_evidence")


def check_exercise(implementation) -> None:
    """用同一组案例检查学习者实现与参考答案。"""
    with TemporaryDirectory(prefix="ingestion-exercise-14-") as directory:
        root = Path(directory)
        publish_demo(root)
        actual = implementation(root, "COD")
        expected = "青禾一号厂-水质接收标准.txt | DEMO-001-C2 | 青禾一号厂 COD ≤ 120 mg/L。"
        assert actual == expected, "应按来源、子块 ID、原文输出证据"
        assert implementation(root, "warranty") is None, "无命中时应返回 None"


if __name__ == "__main__":
    check_exercise(top_evidence)
    print("第 14 课练习通过")
