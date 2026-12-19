"""另存虚构的练习文件，保留已有文件。"""

import argparse
from pathlib import Path


FIXTURE_TEXT = Path(__file__).with_name("acceptance_demo.txt")


def _word(path: Path) -> None:
    from docx import Document

    document = Document()
    document.add_heading("青禾一号厂模拟进水限值", level=1)
    document.add_paragraph("演示数据，不能用于业务决策。")
    table = document.add_table(rows=2, cols=3)
    for row, values in zip(table.rows, [["指标", "限值", "单位"], ["COD", "≤ 120", "mg/L"]]):
        for cell, value in zip(row.cells, values):
            cell.text = value
    document.add_paragraph("备注：适用点位为模拟进水取样点。")
    document.save(path)


def _spreadsheet(path: Path) -> None:
    from openpyxl import Workbook

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "限值"
    sheet.append(["指标", "限值", "单位"])
    sheet.append(["COD", "≤ 120", "mg/L"])
    workbook.save(path)
    workbook.close()


def _pdf(path: Path, *, single_page: bool = False) -> None:
    # 使用 PDF 内置西文字体，便于在没有额外字库的电脑上生成样例。
    line = b"BT /F1 14 Tf 72 715 Td (DEMO ONLY - COD <= 120 mg/L) Tj ET"
    page_ids = b"3 0 R" if single_page else b"3 0 R 6 0 R"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [" + page_ids + b"] /Count " + (b"1" if single_page else b"2") + b" >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(line)} >>\nstream\n".encode("ascii") + line + b"\nendstream",
    ]
    if not single_page:
        objects.extend([
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 7 0 R >>",
            b"<< /Length 0 >>\nstream\n\nendstream",
        ])
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(data))
        data.extend(f"{number} 0 obj\n".encode("ascii") + obj + b"\nendobj\n")
    startxref = len(data)
    data.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for offset in offsets:
        data.extend(f"{offset:010d} 00000 n \n".encode("ascii"))
    data.extend(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{startxref}\n%%EOF\n".encode("ascii"))
    path.write_bytes(data)


def _text(path: Path) -> None:
    path.write_bytes(FIXTURE_TEXT.read_bytes())


BUILDERS = {"txt": _text, "docx": _word, "xlsx": _spreadsheet, "pdf": _pdf}


def build_sources(directory: Path, formats: list[str], *, single_page_pdf: bool = False) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    outputs = {directory / f"acceptance_demo.{name}": BUILDERS[name] for name in formats}
    for path in outputs:
        if path.exists() or path.is_symlink():
            raise FileExistsError(f"练习文件已存在，请换用空目录：{path}")
    for path, write in outputs.items():
        if write is _pdf:
            _pdf(path, single_page=single_page_pdf)
        else:
            write(path)
    return list(outputs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description="生成虚构的文档解析练习资料")
    cli.add_argument("directory", type=Path)
    cli.add_argument("--formats", nargs="+", choices=tuple(BUILDERS), default=list(BUILDERS))
    cli.add_argument("--single-page-pdf", action="store_true", help="生成仅有正文页的 PDF")
    options = cli.parse_args()
    for source in build_sources(options.directory, options.formats, single_page_pdf=options.single_page_pdf):
        print(source)
