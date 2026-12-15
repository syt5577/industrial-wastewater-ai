"""用三个短函数练习编排，再换成前几课的实现。"""


def parse_record(title, text):
    return {"title": title, "text": text}


def transform(record):
    return {"title": record["title"], "text": record["text"].strip()}


def validate_record(record):
    if not record["text"]:
        raise ValueError("正文为空")
    return record


def build_record(title, text):
    parsed = parse_record(title, text)
    cleaned = transform(parsed)
    return validate_record(cleaned)


def main():
    print(build_record("青禾一号厂｜合成规程", "  采样前核对记录。  "))
    try:
        build_record("空白资料", " ")
    except ValueError as error:
        print(f"拦截：{error}")


if __name__ == "__main__":
    main()
