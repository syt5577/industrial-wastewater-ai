"""练习：将文档的适用厂区与生效区间用于候选筛选。"""

from copy import deepcopy

from tutorials.ingestion.examples.lesson_01 import QUERY_DATE, QUERY_PLANT, demo_documents


def select_documents(documents: list[dict], plant: str, at_date: str) -> list[dict]:
    """按讲义契约返回匹配的完整文档，保持输入顺序和内容。"""
    # TODO：解析查询日，然后分别检查每份记录的厂区和有效期。
    # 可以复用示例中的 parse_calendar_date 和 is_effective。
    raise NotImplementedError("请完成 select_documents")


def check_exercise(select) -> None:
    """同一组案例可以检查学习者实现与参考答案。"""
    documents = demo_documents()
    before = deepcopy(documents)
    selected = select(documents, QUERY_PLANT, QUERY_DATE)
    assert selected == [before[0], before[2]], "应只保留 DEMO-002、DEMO-001，按输入顺序返回完整文档"
    assert select(documents, "青禾二号厂", "2026-01-03") == [before[1]], "换厂区和日期后应只保留 DEMO-003"
    assert documents == before, "筛选不得修改输入记录和顺序"

    assert select([], QUERY_PLANT, QUERY_DATE) == [], "没有候选记录时应返回空列表"
    try:
        select([], QUERY_PLANT, "2026-02-30")
    except ValueError:
        pass
    else:
        raise AssertionError("即使候选为空也应拒绝无效的查询日期")


if __name__ == "__main__":
    check_exercise(select_documents)
    print("第 01 课练习通过")
