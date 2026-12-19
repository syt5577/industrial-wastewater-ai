"""父块查找、去重和预算控制参考解法。"""

from tutorials.ingestion.examples.lesson_08 import PASSAGE, make_parent_child


def expand_context(hits: list[dict], parents: dict[str, dict], *, max_parent_chars: int) -> dict:
    if max_parent_chars < 0:
        raise ValueError("max_parent_chars 不可小于零")
    result = {"child_ids": [], "parent_ids": [], "parent_texts": []}
    seen = set()
    used = 0
    for hit in hits:
        metadata = hit["metadata"]
        result["child_ids"].append(metadata["chunk_id"])
        parent_id = metadata["parent_id"]
        if parent_id in seen or parent_id not in parents:
            continue
        text = parents[parent_id]["page_content"]
        if used + len(text) > max_parent_chars:
            continue
        result["parent_ids"].append(parent_id)
        result["parent_texts"].append(text)
        used += len(text)
        seen.add(parent_id)
    return result


if __name__ == "__main__":
    parent, children = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE)
    result = expand_context(children, {parent["metadata"]["parent_id"]: parent}, max_parent_chars=200)
    print(f"保留子块引用：{len(result['child_ids'])}，补充父块：{len(result['parent_ids'])}")
