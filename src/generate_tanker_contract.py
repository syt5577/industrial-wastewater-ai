"""基于已确认的罐车服务协议 Word 模板生成合同初稿（V0.1）。
用法：python generate_tanker_contract.py contract_params_fengtai_demo.json
依赖：python-docx。该脚本只在本地处理文件，不调用外部模型。
"""
import json
import re
import sys
from pathlib import Path
from docx import Document

BASE = Path(__file__).resolve().parent
TEMPLATE = BASE.parent/"templates"/"tanker_contract_template_v0_1.docx"
REQUIRE = ["company_name", "company_credit_code", "registered_address", "source_address",
        "contract_start", "contract_end", "wastewater_name", "unit_price",
        "tax_basis", "tax_rate", "reconciliation_day", "settlement_cycle",
        "payment_days", "client_contact_name", "client_contact_phone",
        "wq_codcr", "wq_cods", "wq_bod5", "wq_ss", "wq_nh4_n",
        "wq_tn", "wq_tp", "wq_oil", "wq_tds", "wq_ph",
]

def iter_paragraphs(doc):
    """遍历主文档正文和表格单元格段落；跳过合并单元格的重复引用。"""
    seen = set()
    for p in doc.paragraphs:
        if p._p not in seen:
            seen.add(p._p)
            yield p
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if p._p not in seen:
                        seen.add(p._p)
                        yield p


def replace_preserving_runs(paragraph, needle, replacement):
    """跨 run 替换占位符，保留段落及未改动 run 的格式。"""
    runs = paragraph.runs
    count = 0
    while True:
        text = "".join(run.text for run in runs)
        pos = text.find(needle)
        if pos < 0:
            break
        end = pos + len(needle)
        offset = 0
        inserted = False
        for run in runs:
            start = offset
            stop = start + len(run.text)
            offset = stop
            if stop <= pos or start >= end:
                continue
            local_left = max(0, pos - start)
            local_right = min(len(run.text), end - start)
            if not inserted:
                run.text = run.text[:local_left] + str(replacement) + run.text[local_right:]
                inserted = True
            else:
                run.text = run.text[:local_left] + run.text[local_right:]
        count += 1
    return count


def generate_contract(params: dict, output_path: Path) -> Path:
    doc = Document(TEMPLATE)
    # 必须确认的字段。未提供就阻止生成，绝不由模型猜测。
    missing = [key for key in REQUIRE if key not in params or params[key] in (None, "")]
    if missing:
        raise ValueError("请先确认以下业务参数：" + "、".join(missing))

    for p in iter_paragraphs(doc):
        for key in REQUIRE:
            replace_preserving_runs(p, "{{ " + key + " }}", str(params[key]))

    unresolved = set()
    for p in iter_paragraphs(doc):
        unresolved.update(re.findall(r"\{\{\s*[a-zA-Z0-9_]+\s*\}\}", p.text))
    if unresolved:
        raise ValueError("还有未替换的字段：" + ", ".join(sorted(unresolved)))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    return output_path


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("用法: python generate_tanker_contract.py 参数:dict [输出.docx]")
    source = Path(sys.argv[1]).expanduser().resolve()
    params = json.loads(
        source.read_text(encoding="utf-8")
    )
    dest = Path(sys.argv[2]).expanduser().resolve() if len(sys.argv) == 3 else BASE / "output" / "罐车合同_生成测试.docx"
    print("合同草稿已生成：", generate_contract(params, dest))
