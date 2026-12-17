"""把简单输入解析成保留原文位置的文本块或表格块。"""

import argparse
import json
from pathlib import Path


def parse_txt(path: Path) -> list[dict]:
    blocks, paragraph = [], []
    lines = path.read_text(encoding="utf-8-sig").split("\n")
    for number, line in enumerate([*lines, ""], start=1):
        if line.strip():
            paragraph.append(line)
        elif paragraph:
            blocks.append({"kind": "text", "text": "\n".join(paragraph),
                           "source": {"line_start": number - len(paragraph), "line_end": number - 1}})
            paragraph = []
    return blocks


def parse_docx(path: Path) -> list[dict]:
    from docx import Document
    from docx.table import Table

    blocks, headings = [], {}
    table_number = 0
    for number, item in enumerate(Document(path).iter_inner_content(), start=1):
        source = {"block": number}
        if isinstance(item, Table):
            table_number += 1
            rows = [[cell.text for cell in row.cells] for row in item.rows]
            blocks.append({"kind": "table", "text": _table_text(rows), "rows": rows,
                           "source": {**source, "table": table_number}, "heading_path": list(headings.values())})
        elif item.text.strip():
            style = item.style.name if item.style else ""
            level_text = style.removeprefix("Heading ")
            is_heading = style.startswith("Heading ") and level_text.isascii() and level_text.isdigit()
            if is_heading:
                level = int(level_text)
                headings = {key: title for key, title in headings.items() if key < level}
                headings[level] = item.text
            blocks.append({"kind": "heading" if is_heading else "text", "text": item.text,
                           "source": source, "heading_path": list(headings.values())})
    return blocks


def _table_text(rows: list[list]) -> str:
    return "\n".join(" | ".join("" if value is None else str(value) for value in row) for row in rows)


def demo_table_block() -> dict:
    """模拟一张带零值和空行的工作表，形状与 parse_xlsx() 的结果一致。"""
    rows = [
        ["指标", "限值", "单位"],
        ["COD", "≤ 120", "mg/L"],
        ["异常次数", 0, None],
        [None, None, None],
    ]
    return {
        "kind": "table",
        "text": _table_text(rows),
        "rows": rows,
        "cell_addresses": [
            ["A1", "B1", "C1"],
            ["A2", "B2", "C2"],
            ["A3", "B3", "C3"],
            ["A4", "B4", "C4"],
        ],
        "source": {"sheet": "限值", "range": "A1:C4"},
    }


def parse_xlsx(path: Path) -> list[dict]:
    from openpyxl import load_workbook
    from openpyxl.utils.cell import get_column_letter, range_boundaries

    workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        blocks = []
        for sheet in workbook.worksheets:
            if sheet.sheet_state != "visible":
                continue
            bounds = sheet.calculate_dimension()
            left, top, right, bottom = range_boundaries(bounds)
            rows = [list(row) for row in sheet.iter_rows(min_row=top, max_row=bottom,
                                                         min_col=left, max_col=right, values_only=True)]
            if not any(value is not None for row in rows for value in row):
                continue
            addresses = [[f"{get_column_letter(column)}{row}" for column in range(left, right + 1)]
                         for row in range(top, bottom + 1)]
            blocks.append({"kind": "table", "text": _table_text(rows), "rows": rows, "cell_addresses": addresses,
                           "source": {"sheet": sheet.title, "range": bounds}})
        return blocks
    finally:
        workbook.close()


def parse_pdf(path: Path) -> list[dict]:
    import pdfplumber

    blocks = []
    with pdfplumber.open(path) as document:
        for number, page in enumerate(document.pages, start=1):
            text = page.extract_text() or ""
            kind = "text" if text.strip() else "needs_review"
            blocks.append({"kind": kind, "text": text, "source": {"page": number}})
    return blocks


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="解析教程的简单合成资料")
    sample = Path(__file__).resolve().parents[1] / "fixtures" / "acceptance_demo.txt"
    cli.add_argument("path", nargs="?", type=Path, default=sample)
    source = cli.parse_args().path
    parsers = {".txt": parse_txt, ".docx": parse_docx, ".xlsx": parse_xlsx, ".pdf": parse_pdf}
    handler = parsers.get(source.suffix.lower())
    if handler is None:
        cli.error("支持 .txt、.docx、.xlsx、.pdf")
    print(json.dumps(handler(source), ensure_ascii=False, indent=2, default=str))
