"""练习：用清单读取函数对比两份不可变快照。"""

from pathlib import Path
from tempfile import TemporaryDirectory

from tutorials.ingestion.examples.lesson_13 import demo_rows, publish_snapshot


def compare_first_child(root: Path, previous_id: str) -> dict:
    """返回两份快照的编号及首条子块文本，空快照的文本为 None。"""
    # TODO：复用 read_snapshot，分别按给定编号和当前指针读取两份快照。
    # 按讲义约定返回四个字段，并处理每份快照的空子块列表。
    raise NotImplementedError("请先完成 compare_first_child")


def check_exercise(implementation) -> None:
    """用同一组案例检查学习者实现与参考答案。"""
    with TemporaryDirectory(prefix="ingestion-exercise-13-") as directory:
        root = Path(directory)
        previous_id = publish_snapshot(root, *demo_rows(1))
        current_id = publish_snapshot(root, *demo_rows(2))
        expected = {
            "previous_id": previous_id,
            "current_id": current_id,
            "previous_text": "青禾一号厂 COD ≤ 150 mg/L。",
            "current_text": "青禾一号厂 COD ≤ 120 mg/L。",
        }
        assert implementation(root, previous_id) == expected, "应分别返回两个版本的编号和首条证据"

        empty_id = publish_snapshot(root, [], [], [])
        actual = implementation(root, previous_id)
        assert actual == {**expected, "current_id": empty_id, "current_text": None}, "空当前版的文本应为 None"

        try:
            implementation(root, "../outside")
        except ValueError:
            pass
        else:
            raise AssertionError("历史快照编号非法时，应传递读取错误")


if __name__ == "__main__":
    check_exercise(compare_first_child)
    print("第 13 课练习通过")
