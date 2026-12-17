"""规范换行与元数据，保留技术文本的原始表达。"""

from datetime import date
import json


DEMO_BLOCK = {
    "kind": "text",
    "text": "青禾一号厂（合成数据）\r\nCOD ≤ 120 mg/L（虚构限值）\r取样后核对 pH 6–9。",
    "source": {"line_start": 3, "line_end": 5},
}
DEMO_METADATA = {"doc_id": "DEMO-QH-001", "plant": "青禾一号厂", "effective_date": "2026-01-15"}


def normalize_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def normalize_metadata(values: dict) -> dict:
    metadata = dict(values)
    for key in ("plant", "version", "effective_date"):
        metadata.setdefault(key, None)
    effective_date = metadata["effective_date"]
    if effective_date is not None:
        message = "effective_date 必须使用 YYYY-MM-DD"
        if not isinstance(effective_date, str):
            raise ValueError(message)
        try:
            valid = date.fromisoformat(effective_date).isoformat() == effective_date
        except ValueError as exc:
            raise ValueError(message) from exc
        if not valid:
            raise ValueError(message)
    return metadata


if __name__ == "__main__":
    print(f"正文输入 {DEMO_BLOCK['text']!r}")
    print(json.dumps(
        {
            "kind": DEMO_BLOCK["kind"],
            "text": normalize_text(DEMO_BLOCK["text"]),
            "source": dict(DEMO_BLOCK["source"]),
            "metadata": normalize_metadata(DEMO_METADATA),
        },
        ensure_ascii=False,
        indent=2,
    ))
