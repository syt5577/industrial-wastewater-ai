"""Generate fictional wastewater teaching fixtures outside the repository unless requested."""

import argparse
from io import BytesIO
from pathlib import Path

from docx import Document
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


def generate(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    word_names = ("text", "mixed", "image_only", "table_image", "diagram")
    pdf_names = ("native", "scanned", "mixed")
    for names, extension in ((word_names, "docx"), (pdf_names, "pdf")):
        for name in names:
            path = root / f"{name}.{extension}"
            if path.exists() or path.is_symlink():
                raise FileExistsError(f"样例文件已存在，请使用单独目录: {path}")
    raster = Image.new("RGB", (620, 240), "white")
    draw = ImageDraw.Draw(raster)
    draw.rectangle((25, 30, 270, 140), outline="black", width=3)
    draw.rectangle((340, 30, 590, 140), outline="black", width=3)
    draw.line((270, 85, 340, 85), fill="black", width=4)
    draw.polygon(((340, 85), (328, 78), (328, 92)), fill="black")
    font = ImageFont.load_default(size=24)
    draw.text((42, 65), "DEMO inlet", fill="black", font=font)
    draw.text((355, 65), "DEMO sampling", fill="black", font=font)
    draw.text((35, 175), "Fictional table: COD <= 120 mg/L", fill="black", font=font)
    buffer = BytesIO()
    raster.save(buffer, format="PNG")
    png = buffer.getvalue()

    for name in word_names:
        doc = Document()
        if name != "image_only":
            doc.add_heading("虚构污水站演练规程", level=1)
            doc.add_paragraph("只用于演练，现场条件以正式规程为准。")
        if name == "table_image":
            table = doc.add_table(rows=2, cols=2)
            table.cell(0, 0).text = "项目"
            table.cell(0, 1).text = "资料"
            table.cell(1, 0).text = "采样"
            table.cell(1, 1).paragraphs[0].add_run().add_picture(BytesIO(png))
        elif name != "text":
            doc.add_picture(BytesIO(png))
            if name == "diagram":
                doc.add_picture(BytesIO(png))
        if name in {"mixed", "table_image"}:
            doc.add_paragraph("下文为模拟采样记录。")
        doc.save(root / f"{name}.docx")

    for name in pdf_names:
        pdf = Canvas(str(root / f"{name}.pdf"))
        if name != "scanned":
            pdf.drawString(48, 764, "DEMO native sampling procedure. Fictional data only.")
        if name != "native":
            pdf.drawImage(ImageReader(raster), 48, 410, width=490, height=190)
        pdf.showPage()
        pdf.save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="生成虚构工业污水演练文档")
    parser.add_argument("output", type=Path)
    generate(parser.parse_args().output)
