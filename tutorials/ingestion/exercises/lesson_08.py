"""练习 08：为命中结果补充去重后的父块上下文。"""


def expand_context(hits: list[dict], parents: dict[str, dict], *, max_parent_chars: int) -> dict:
    # 保留所有子块引用，按命中顺序查 parent_id。
    # 每个父块最多添加一次，预算只计入补充的父块内容。
    raise NotImplementedError("请补全父块查找与预算控制")


def check_exercise(expand) -> None:
    """验证命中顺序、重复父块、累计预算和缺失父块。"""
    parent_texts = {"P01": "限值与处置", "P02": "水样流程说明", "P03": "复核"}
    parents = {
        parent_id: {"page_content": text, "metadata": {"parent_id": parent_id}}
        for parent_id, text in parent_texts.items()
    }
    input_hits = [
        ("C01", "P01", "常规接收"),
        ("C02", "P01", "超限复核"),
        ("C03", "P02", "水样流程"),
        ("C04", "P03", "复核记录"),
        ("C05", "P99", "旧版记录"),
    ]
    hits = [
        {"page_content": text, "metadata": {"chunk_id": child_id, "parent_id": parent_id}}
        for child_id, parent_id, text in input_hits
    ]
    child_ids = ["C01", "C02", "C03", "C04", "C05"]
    result = expand(hits, parents, max_parent_chars=7)
    assert result == {
        "child_ids": child_ids,
        "parent_ids": ["P01", "P03"],
        "parent_texts": ["限值与处置", "复核"],
    }, "保留全部子块引用，跳过重复、超预算或缺失的父块，继续检查后续命中"
    assert expand(hits, parents, max_parent_chars=0) == {
        "child_ids": child_ids, "parent_ids": [], "parent_texts": [],
    }, "零预算仍保留全部命中引用"
    try:
        expand(hits, parents, max_parent_chars=-1)
    except ValueError:
        pass
    else:
        raise AssertionError("负的父块预算应触发 ValueError")


if __name__ == "__main__":
    check_exercise(expand_context)
    print("第 08 课练习通过")
