"""生成可检索的子块和共享章节父块。"""

from hashlib import sha256
import json
import re


PASSAGE = (
    "青禾一号厂教学接收规则\nCOD ≤ 120 mg/L，适用于常规接收。\n\n"
    "结果超限时先复核采样记录，复核完成后按教学流程登记。"
)


def make_parent_child(
    doc_id: str,
    revision_id: str,
    text: str,
    *,
    source_file: str = "",
    source_anchor: str = "",
    child_texts: list[str] | None = None,
) -> tuple[dict, list[dict]]:
    """将一个教学章节转换为父块及按段落划分的子块。"""
    parent_text = text.replace("\r\n", "\n").strip()
    if child_texts is None:
        child_texts = re.split(r"\n(?:[ \t]*\n)+", parent_text)
    paragraphs = [paragraph.strip() for paragraph in child_texts if paragraph.strip()]
    if not parent_text or not paragraphs:
        raise ValueError("父块必须含有正文和至少一个非空子块")

    def stable_id(kind: str, *parts) -> str:
        key = json.dumps([kind, *parts], ensure_ascii=False).encode("utf-8")
        return f"{kind}_{sha256(key).hexdigest()[:24]}"

    parent_id = stable_id("P", doc_id, revision_id, source_anchor, parent_text)
    metadata = {
        "doc_id": doc_id,
        "revision_id": revision_id,
        "parent_id": parent_id,
        "source_file": source_file,
        "source_anchor": source_anchor,
        "content_type": "text",
    }
    parent = {"page_content": parent_text, "metadata": metadata}
    children = [
        {
            "page_content": paragraph,
            "metadata": {
                **metadata,
                "chunk_id": stable_id("C", parent_id, number, paragraph),
                "paragraph_index": number,
            },
        }
        for number, paragraph in enumerate(paragraphs, start=1)
    ]
    return parent, children


if __name__ == "__main__":
    parent, children = make_parent_child("D_QH01", "D_QH01@demo", PASSAGE, source_file="青禾教学手册.md")
    parent_index = {parent["metadata"]["parent_id"]: parent}
    matched_child = children[1]
    context = parent_index[matched_child["metadata"]["parent_id"]]
    print(f"父块：1，子块：{len(children)}")
    print(f"命中子块：{matched_child['page_content']}")
    print(f"命中子块本身包含限值：{'≤ 120 mg/L' in matched_child['page_content']}")
    print(f"按 parent_id 查到的父块包含限值：{'≤ 120 mg/L' in context['page_content']}")
