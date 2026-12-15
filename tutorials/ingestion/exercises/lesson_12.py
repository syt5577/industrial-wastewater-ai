"""练习：任一合成文件失败，调用方不可拿到一半的数据。"""

from tutorials.ingestion.examples.lesson_12 import build_record


def prepare_release(rows):
    """按照输入顺序转换。出错时给出文件名和原因。"""
    # TODO: 复用 build_record。只有全部成功才返回可发布记录。
    raise NotImplementedError("自己完成批次编排")


def check():
    assert len(prepare_release([("接收.txt", " 核对采样口。 ")])) == 1
    try:
        prepare_release([("接收.txt", "核对采样口。"), ("空白.txt", "")])
    except ValueError as error:
        assert "空白.txt" in str(error)
    else:
        raise AssertionError("失败的批次需要阻止发布")
    print("第 12 课自测通过")


if __name__ == "__main__":
    check()
