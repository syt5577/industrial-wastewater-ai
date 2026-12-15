"""课后参考：批次编排负责标注失败来源和决定是否返回。"""

from tutorials.ingestion.examples.lesson_12 import build_record


def prepare_release(rows):
    prepared = []
    for name, text in rows:
        try:
            prepared.append(build_record(name, text))
        except ValueError as error:
            raise ValueError(f"{name}：{error}") from error
    return prepared


def main():
    print(prepare_release([("接收.txt", " 核对采样口。 ")]))
    try:
        prepare_release([("接收.txt", "核对采样口。"), ("空白.txt", "")])
    except ValueError as error:
        print(error)


if __name__ == "__main__":
    main()
