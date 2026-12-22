"""Conservative fallback for unmarked PDF and spreadsheet header rows."""

import re


# Compare labels only. This helper never changes any original cell content.
LABELS = {
    "项目", "检测项目", "指标", "指标名称", "参数", "参数名称", "名称", "序号", "单位",
    "规格", "限制", "限值", "标准值", "上限", "下限", "数值", "值", "实测值", "结果",
    "工况", "统计口径", "备注", "parameter", "item", "index", "name", "unit", "units",
    "limit", "value", "result", "remarks", "condition", "no.",
}
UNIT_SUFFIX = re.compile(r"\s*[(（]\s*(?:mg/l|g/l|mg/m[³3]|m[³3]/h|l/s|kg|%|℃|°c|kpa|mpa)\s*[)）]\s*$", re.I)


def likely_single_header(row, *, has_body: bool) -> bool:
    if not has_body or len(row) < 2 or not all(isinstance(cell, str) for cell in row):
        return False
    labels = [UNIT_SUFFIX.sub("", cell.strip()).strip().casefold() for cell in row]
    return all(label in LABELS for label in labels) and len(set(labels)) == len(labels)
