"""对同一份合成文本比较三种切片边界。"""

import json
import re

from .lesson_05 import normalize_text


DEMO_TEXT = (
    "# 接收检查\n"
    "青禾一号厂（合成数据）。\n\n"
    "COD ≤ 120 mg/L（虚构限值）。\n\n"
    "# 记录归档\n"
    "将核对结果登记在演练记录。"
)


def _paragraphs(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"\n(?:[ \t]*\n)+", text) if part.strip()]


def _sections(text: str) -> list[str]:
    lines = text.splitlines(keepends=True)
    starts = [index for index, line in enumerate(lines) if re.match(r"^#{1,6}[ \t]+\S", line)]
    if not starts:
        return _paragraphs(text)
    if starts[0] > 0:
        starts.insert(0, 0)
    stops = starts[1:] + [len(lines)]
    sections = []
    for start, stop in zip(starts, stops):
        section = "".join(lines[start:stop]).strip()
        if section:
            sections.append(section)
    return sections


def chunk_text(text: str, strategy: str = "section", size: int = 80) -> list[str]:
    if strategy not in ("fixed", "paragraph", "section"):
        raise ValueError(f"未知切片策略 {strategy}")
    if type(size) is not int or size < 1:
        raise ValueError("size 必须是正整数")
    text = normalize_text(text)
    if not text.strip():
        return []
    if strategy == "fixed":
        return [text[start:start + size] for start in range(0, len(text), size)]
    if strategy == "paragraph":
        return _paragraphs(text)
    return _sections(text)


if __name__ == "__main__":
    for method in ("fixed", "paragraph", "section"):
        chunks = chunk_text(DEMO_TEXT, method, size=16)
        print(f"{method} {json.dumps(chunks, ensure_ascii=False)}")
