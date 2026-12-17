"""练习：转换全部合成文件后，返回一个待发布批次。"""


def prepare_release(rows: list[tuple[str, str]]) -> list[dict]:
    """按输入顺序转换，任一条失败时抛出带文件名和原因的 ValueError。"""
    # TODO：复用示例中的 build_record()，全部成功后再返回结果。
    raise NotImplementedError("请完成 prepare_release")


def check_exercise(prepare) -> None:
    rows = [("02-接收.txt", " 核对采样口。 "), ("01-记录.txt", " 保存演练记录。 ")]
    original = list(rows)
    assert prepare(rows) == [
        {"title": "02-接收.txt", "text": "核对采样口。"},
        {"title": "01-记录.txt", "text": "保存演练记录。"},
    ], "应按调用方传入的顺序返回两个完整记录"
    assert rows == original, "编排不应修改输入"
    assert prepare([]) == [], "空列表应返回空列表"

    try:
        prepare([rows[0], ("空白.txt", " \n\t")])
    except ValueError as error:
        assert "空白.txt" in str(error) and "正文为空" in str(error), "应保留文件名与失败原因"
    else:
        raise AssertionError("第二份失败时不能返回已转换的第一份")


if __name__ == "__main__":
    check_exercise(prepare_release)
    print("第 12 课练习通过")
