"""手写固定切片并检查虚构技术条款是否保持完整。"""

from ..examples.lesson_05 import normalize_text
from ..examples.lesson_06 import DEMO_TEXT, chunk_text


def split_fixed(text: str, size: int) -> list[str]:
    # TODO：校验 size，规范换行，再用零基、右开区间切分。
    # TODO：保留有内容的文档末尾不足 size 的片段及全部空格。
    raise NotImplementedError("请完成固定长度切片")


def whole_clause_exists(chunks: list[str], clause: str) -> bool:
    # TODO：先拒绝空白条款，再逐块检查完整条款是否出现。
    # TODO：加一个例子，证明两个块拼起来才完整时返回 False。
    raise NotImplementedError("完成完整条款检查后再运行")


def check_exercise(split, contains) -> None:
    clause = "COD ≤ 120 mg/L"
    assert split(clause, 9) == ["COD ≤ 120", " mg/L"], "使用长度为 9 的切口，保留末块和块首空格"
    assert split(" A\r\nB ", 2) == [" A", "\nB", " "], "先规范换行，保留非空文档中的所有字符"
    assert split(" \r\n ", 2) == [], "全空白的原件应返回空列表"
    for invalid in (0, -1, True):
        try:
            split("合成文本", invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"非法 size={invalid!r} 应触发 ValueError")

    fixed = split(DEMO_TEXT, 16)
    assert "".join(fixed) == normalize_text(DEMO_TEXT), "合并固定块应还原换行规范化后的原文"
    assert not contains(["COD ≤ ", "120 mg/L"], clause), "条款要完整出现在单个块内"
    assert not contains(fixed, clause), "当前切口拆开了单位"
    assert contains(chunk_text(DEMO_TEXT, "paragraph"), clause), "同一段落内的完整条款应命中"
    assert contains(chunk_text(DEMO_TEXT, "section"), clause), "章节块应保留完整条款"
    try:
        contains([], " ")
    except ValueError:
        pass
    else:
        raise AssertionError("待检查条款为空白时应触发 ValueError")


if __name__ == "__main__":
    check_exercise(split_fixed, whole_clause_exists)
    print("第 06 课练习通过")
