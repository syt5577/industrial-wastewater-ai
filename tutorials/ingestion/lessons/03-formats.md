# 第 03 课 · 解析 TXT、DOCX、PDF、XLSX

**学习层级**　必须独立掌握格式分发、文本段落和位置字段。能够理解和修改 Word 标题、PDF 页码及 Excel 单元格提取。仅需了解 OCR 复核和复杂版面处理。

## 企业问题

同一个模拟进水限值可能出现在文本制度、Word 表格、PDF 正文和 Excel 工艺表中。业务需要在检索命中后找回原页、原段或原单元格，并同时核对指标、比较符号、单位和适用点位。本课沿用青禾一号厂虚构资料。 [第 02 课](02-scan.md)

## 前置知识

会读取文件，能理解列表、字典、`enumerate(start=1)` 和 `with`。TXT 示例只用标准库。运行 Word、PDF、Excel 示例前，从仓库根目录安装项目已有的固定版本依赖。

```bash
python -m pip install -r requirements-ingestion.txt
```

## 技术原理

解析器从文件提取有序块。教学块共有 `kind`、`text`、`source` 三个字段，并按格式补充结构。保留坐标后，后续切片可以把来源带到检索引用中。

| 格式 | 教学提取方式 | 位置和结构 | 核对重点 |
|---|---|---|---|
| TXT | `Path.read_text()`，按空行分段 | `line_start`、`line_end` 含首尾行 | 编码、空行、标点 |
| DOCX | `python-docx` 按正文顺序遍历段落与表格 | `block`、`table`、标题路径及二维 `rows` | 标题样式、表格与备注顺序。Word 的页码随版面设置变化 |
| PDF | `pdfplumber` 逐页读取原生文本 | `page` 从 1 开始 | 无文字层或多栏顺序问题需要复核，OCR 结果需要对照原图 |
| XLSX | `openpyxl` 只读打开可见工作表 | `sheet`、`range`、`rows` 与二维 `cell_addresses` | 表头、公式、空值和单元格地址。简例每张 Sheet 按一个连续矩形处理 |

## 最小示例

先运行纯文本版本。可选的合成资料生成器不会覆盖已有练习文件。重复生成时换一个目录。

```bash
python -m tutorials.ingestion.examples.lesson_03
python -m tutorials.ingestion.fixtures.build_sources ingestion_demo_input --formats txt docx pdf xlsx
python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.docx
python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.pdf
python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.xlsx
```

示例用文件后缀找到解析函数，各函数共用列表输出。跨格式提取完成后再执行清洗和切片。 [解析示例](../examples/lesson_03.py) · [虚构资料生成器](../fixtures/build_sources.py)

## 输入/输出与结果

- TXT 默认样例输出三个块。含 `COD ≤ 120 mg/L` 的块从原件第 4 行到第 5 行。
- DOCX 输出标题、说明、表格和备注。表格的位置为 `{"block": 3, "table": 1}`，数据行是 `["COD", "≤ 120", "mg/L"]`。
- PDF 第 1 页含 `DEMO ONLY - COD <= 120 mg/L`。样例用内置西文字体，以 ASCII `<=` 表达其虚构限值。第 2 页是故意留空的示例页，输出 `needs_review`。它演示先记录空白页再判断原因。生成只有文字页的 PDF 时增加 `--single-page-pdf`。
- XLSX 输出 `source={"sheet": "限值", "range": "A1:C2"}`。值 `≤ 120` 位于 `B2`，单位 `mg/L` 位于 `C2`。

## 分步骤练习

1. 给 TXT 临时副本的前两段之间增加一个空行。重跑后观察第二段定位从第 4 行移动到第 5 行，正文保持相同。
2. 查看 DOCX 输出，区分 `block` 和 `table` 两种计数。观察表格处于标题和备注之间。
3. 用 `--single-page-pdf` 生成另一份 PDF，与两页版比较 `kind`、页码和页数。说明缺少可读文字时为什么需要人工复核。
4. 把 XLSX 输出的 `cell_addresses` 和 `rows` 逐格对齐，确认 `B2` 的值和 `C2` 的单位。试着在练习副本中置空一个数据格，检查 `None` 和 `0` 是否能区分。

## 独立代码任务

实现 `rows_by_header(block)`。输入是示例 `parse_xlsx()` 产出的一个表格块，首行是单层列名。逐行返回 `{"sheet": ..., "cells": {列名: {"value": ..., "address": ...}}}`。拒绝空白或重复列名，跳过整行均为 `None` 的行，其他空单元格保持 `None`，列和值的数量不一致时报告错误。 [练习模板](../exercises/lesson_03.py) · [参考解答](../solutions/lesson_03.py)

## 常见错误与排查

- TXT 出现乱码或读取失败时，核实文件编码。若文件误以 `.txt` 保存却实为二进制，请从文件来源修复。
- 同一段落和表格被分开遍历时，输出次序容易改变。查看 `iter_inner_content()` 和块序号，定位相关备注是否跟在表格后。
- PDF 抽到的文字为空、跨栏顺序错误或漏掉表格时，依据页码查看原件再配置区域和复核方式。页码与文字是否可靠需要分别核对。
- `data_only=True` 只能读取已有的 Excel 公式缓存，可能得到 `None`。教学示例用 `data_only=False` 保留公式原文，公式文本不能直接当作已经验证的水质结果。

## 验收标准

- TXT 有行号，DOCX 有块号及标题路径，PDF 有页码，XLSX 有 Sheet、区域和单元格坐标。
- DOCX 和 XLSX 都能保留虚构 `COD` 行的比较符号及单位。PDF 空白页返回明确的 `needs_review` 块。
- 参考解答能得到 `cells["限值"] == {"value": "≤ 120", "address": "B2"}`，并拒绝重复表头。

## 正式项目对照

- `parsers.parse()` 按后缀分发，返回 `ParsedDocument(blocks, issues)`。正文、层级、原文范围和表格在 `ParsedBlock` 中各有位置。 [解析分发](../../../src/ingest/parsers/__init__.py#L14) · [块与问题模型](../../../src/ingest/models.py#L25)
- `text.parse_text()` 在 TXT 之上支持 Markdown 标题、围栏代码、列表及管道表格并记录行范围。`word.parse_docx()` 和 `_parse_body()` 处理原件正文顺序，另支持标题级别、表头配置、脚注和表格备注。 [TXT/Markdown](../../../src/ingest/parsers/text.py#L145) · [DOCX](../../../src/ingest/parsers/word.py#L209)
- `pdf.parse_pdf()` 还会判断缺少可靠原生文本的页面，保存页码及区域；需要 OCR 时通过 `_read_ocr()` 记录置信度和复核信息。`workbook.parse_xlsx()` 支持指定范围和表头，保留合并来源、公式和缓存状态。 [PDF](../../../src/ingest/parsers/pdf.py#L280) · [OCR 复核](../../../src/ingest/parsers/pdf.py#L92) · [XLSX](../../../src/ingest/parsers/workbook.py#L57)
- 第 04 课会在这些解析块的基础上清洗和归一化，继续保留引用位置。

## 面试问题

1. PDF 有文本层，但复制出来的数字和比较符号位置错误，如何定位和阻止错误值进入索引？
2. Excel 公式和值的缓存有何区别？为什么表格坐标和字面值应同时保留？
3. 怎样验证 Word 表格仍在原来的正文位置，且上下文中的标题和备注可以被找回？
