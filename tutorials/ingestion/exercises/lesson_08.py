"""练习 08：为命中结果补充去重后的父块上下文。"""

from tutorials.ingestion.examples.lesson_08 import PASSAGE, make_parent_child


def expand_context(hits: list[dict], parents: dict[str, dict], *, max_parent_chars: int) -> dict:
    # 保留所有子块引用，按命中顺序查 parent_id。
    # 每个父块最多添加一次，预算只计入补充的父块内容。
    raise NotImplementedError("请补全父块查找与预算控制")


if __name__ == "__main__":
    parent, children = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE)
    result = expand_context(children, {parent["metadata"]["parent_id"]: parent}, max_parent_chars=200)
    print(f"保留子块引用：{len(result['child_ids'])}，补充父块：{len(result['parent_ids'])}")
