"""示例资料为虚构内容，用于练习正文与元数据建模。"""

import json


def make_document(
    text: str, *, doc_id: str, title: str, source_file: str, plant: str | None = None
) -> dict:
    if not text.strip():
        raise ValueError("正文不能为空")
    if not all(value.strip() for value in (doc_id, title, source_file)):
        raise ValueError("编号、标题和来源文件不能为空")
    return {
        "page_content": text,
        "metadata": {
            "doc_id": doc_id,
            "document_title": title,
            "plant": plant,
            "source_file": source_file,
        },
    }


if __name__ == "__main__":
    document = make_document(
        "演示数据，不能用于业务决策。COD ≤ 120 mg/L。",
        doc_id="DEMO-001",
        title="模拟进水限值",
        source_file="acceptance_demo.txt",
        plant="青禾一号厂",
    )
    print(json.dumps(document, ensure_ascii=False, indent=2))
