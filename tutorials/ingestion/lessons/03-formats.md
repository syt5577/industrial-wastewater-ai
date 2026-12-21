# 第 03 课 · 解析不同格式并保留可回查的位置

## 企业问题与本课目标

一条模拟进水限值可能来自 TXT 制度、Word 表格、PDF 正文或 Excel 工艺表。读者需要同时核对指标、比较符号、单位和原文位置。**本课把这些文件解析成带位置的块，并能把一行 Excel 数据还原到原工作表的具体单元格。** 使用青禾一号厂的虚构资料。 [第 02 课](02-scan.md)

前置知识是文件读取、列表索引、`enumerate(start=1)` 和 `with`。TXT 和独立练习只用标准库。DOCX、PDF、XLSX 示例使用仓库已有的固定版本依赖。

- **A级 · 理解、修改和调试**　说清 `kind`、`text`、`source` 的分工，能按下标将表头、字段值和坐标对齐。
- **B级 · 理解设计并能阅读和调用**　能说明 TXT 行号、Word 块号、PDF 页码和 Excel 单元格位置各如何回查。
- **C级 · 了解即可**　了解生产项目如何记录 OCR 复核、合并单元格和 Excel 公式缓存。

## 跟着数据走

污水厂的工艺限值常来自工作簿。需要复核答案时，现场人员要能打开原文件、定位工作表并找到对应格子。

- **运行文件解析**。无参数命令读取 `fixtures/acceptance_demo.txt`，使用 `parse_txt(path)`，输出带行号的块列表，其中限值位于第 4–5 行。要看 Excel 输入，按本课后面的生成命令创建工作簿，再将其路径交给同一模块入口。入口选择 `parse_xlsx(path)`，将实际单元格读成解析块。
- **运行内存练习**。`demo_table_block()` 定义在 [examples/lesson_03.py](../examples/lesson_03.py#L51)，它创建并返回一个虚构 XLSX 解析块，调用时不传参数，也不读磁盘。练习和参考答案都用这份数据。从仓库根目录启动 `python` 后，可以先实际取出 `block`。

```python
from tutorials.ingestion.examples.lesson_03 import demo_table_block

block = demo_table_block()
print(block["rows"][1])            # ['COD', '≤ 120', 'mg/L']
print(block["cell_addresses"][1])  # ['A2', 'B2', 'C2']
```

`rows` 放值，第一行是表头。`cell_addresses` 放同一批格子的 A1 坐标，两张表相同下标代表同一个格子。先按第 2 行、第 2 列找出值 `≤ 120` 和地址 `B2`，再用第一行同一列的 `限值` 作键。初读参考答案时，可以把 `zip(headers, row, coordinates)` 想成先验证等宽，再用 `for index in range(len(headers))` 逐一取三张列表的第 `index` 项。下面的完整结果之所以按表头组织，是为了能直接用 `record["cells"]["限值"]` 取出值和地址，即使列顺序变化，也可按列名读取。

一条审核线索可以写成 `acceptance_demo.xlsx → 限值 → B2`。文件名由调用方保留，`rows_by_header()` 的返回结果提供工作表与格子，方便核对被引用的证据。毕业项目通过自己的表格分支传递工作表和行范围，正式工程在表格切片时保留来源信息。 [毕业项目表格处理](../capstone.py#L29) · [正式切片](../../../src/ingest/chunking.py#L222)

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_03`。

## 输入、字段与预期输出

解析器接收一份原件的 `Path`，返回依原文顺序排列的块列表。各块都有 `kind`、`text`、`source`。下表给出同一模拟限值在各格式中的输入位置。

| 输入文件 | 原件里的证据位置 | 解析结果 |
| --- | --- | --- |
| `acceptance_demo.txt` | 第 4–5 行 | `text` 块和起止行号 |
| `acceptance_demo.docx` | 正文块 3 的第 1 个表格 | `table` 块、二维 `rows` 和标题路径 |
| `acceptance_demo.pdf` | 第 1 页为原生文本，第 2 页留空 | `text` 和 `needs_review` 各一块，均记录 1 基页码 |
| `acceptance_demo.xlsx` | 「限值」工作表的 `A1:C2` | `table` 块及平行的 `rows` 和 `cell_addresses` |

下面是这些原件里的完整代表块。PDF 使用内置西文字体，样例原文采用 `<=`。

```json
{
  "kind": "text",
  "text": "适用点位：模拟进水取样点。\nCOD ≤ 120 mg/L。",
  "source": {"line_start": 4, "line_end": 5}
}
```

```json
{
  "kind": "table",
  "text": "指标 | 限值 | 单位\nCOD | ≤ 120 | mg/L",
  "rows": [["指标", "限值", "单位"], ["COD", "≤ 120", "mg/L"]],
  "source": {"block": 3, "table": 1},
  "heading_path": ["青禾一号厂模拟进水限值"]
}
```

```json
[
  {"kind": "text", "text": "DEMO ONLY - COD <= 120 mg/L", "source": {"page": 1}},
  {"kind": "needs_review", "text": "", "source": {"page": 2}}
]
```

```json
{
  "kind": "table",
  "text": "指标 | 限值 | 单位\nCOD | ≤ 120 | mg/L",
  "rows": [["指标", "限值", "单位"], ["COD", "≤ 120", "mg/L"]],
  "cell_addresses": [["A1", "B1", "C1"], ["A2", "B2", "C2"]],
  "source": {"sheet": "限值", "range": "A1:C2"}
}
```

独立练习使用 `demo_table_block()`。它沿用最后一种块的完整结构，在同一张模拟工作表的内存记录中添加零值和空值，便于只用标准库练习。输入如下，JSON 的 `null` 在 Python 中是 `None`。

```json
{
  "kind": "table",
  "text": "指标 | 限值 | 单位\nCOD | ≤ 120 | mg/L\n异常次数 | 0 | \n |  | ",
  "rows": [["指标", "限值", "单位"], ["COD", "≤ 120", "mg/L"], ["异常次数", 0, null], [null, null, null]],
  "cell_addresses": [["A1", "B1", "C1"], ["A2", "B2", "C2"], ["A3", "B3", "C3"], ["A4", "B4", "C4"]],
  "source": {"sheet": "限值", "range": "A1:C4"}
}
```

练习输出用列名索引每个字段。每条记录的 `sheet` 是工作表名，`cells` 里的 `value` 与 `address` 源自同一格。完整预期如下。

```json
[
  {
    "sheet": "限值",
    "cells": {
      "指标": {"value": "COD", "address": "A2"},
      "限值": {"value": "≤ 120", "address": "B2"},
      "单位": {"value": "mg/L", "address": "C2"}
    }
  },
  {
    "sheet": "限值",
    "cells": {
      "指标": {"value": "异常次数", "address": "A3"},
      "限值": {"value": 0, "address": "B3"},
      "单位": {"value": null, "address": "C3"}
    }
  }
]
```

## 从最小实现到完整示例

1. **用 TXT 看正文如何带上位置。** 文件读入后按行编号，从 1 开始。空行遇到已积累的正文时，将当前块写入列表。第 6 行触发写入了第 4–5 行的段落。末尾追加一个用于触发写入的空字符串，让最后一段在没有空行时也能被收录。运行命令后找到上面的 TXT 块。

   ```console
   python -m tutorials.ingestion.examples.lesson_03
   ```

2. **将每种坐标与原件对照。** 先生成一套合成文件。DOCX 的 `iter_inner_content()` 保持段落、表格和备注的相对顺序，`block` 和 `table` 分别计数。PDF 的页码从 1 开始，空白示例页会得到 `needs_review`，供读者核对为什么缺少可读文字。Excel 示例把有内容的工作表范围读成二维矩阵。将输出中的 `sheet` 与 `range` 对照原表。

   ```console
   python -m pip install -r requirements-ingestion.txt
   python -m tutorials.ingestion.fixtures.build_sources ingestion_demo_input --formats txt docx pdf xlsx
   python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.docx
   python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.pdf
   python -m tutorials.ingestion.examples.lesson_03 ingestion_demo_input/acceptance_demo.xlsx
   ```

   再生成一遍时使用新的目录。要生成只有正文的一页 PDF，可加 `--single-page-pdf`。

3. **手推 Excel 的一格。** 坐标 `B2` 指原表第 2 行第 B 列。两张 Python 列表从零开始，所以这个格在两张矩阵里的下标都是 `[1][1]`。列名来自表头行，列下标仍然是 1。运行下列片段可以核对这个中间结果。

   ```python
   from tutorials.ingestion.examples.lesson_03 import demo_table_block

   block = demo_table_block()
   rows = block["rows"]
   addresses = block["cell_addresses"]
   name = rows[0][1]
   field = {"value": rows[1][1], "address": addresses[1][1]}
   print(name, field)  # 限值 {'value': '≤ 120', 'address': 'B2'}
   ```

4. **把一格推广到一行。** 三个列下标分别对应 `A2`、`B2` 和 `C2`。先核对矩阵的行数与列宽，再用下标循环或 `zip()` 逐列读取。普通 `zip()` 会在较短的一组结束时停止，因此先行检查可以暴露少格。判断空行时逐格检查 `value is None`。数字 `0` 在布尔判断中为假，但它仍是原样保留的有效值。 [示例源码](../examples/lesson_03.py) · [合成文件生成器](../fixtures/build_sources.py)

## 独立练习

编辑 [exercises/lesson_03.py](../exercises/lesson_03.py) 的 `rows_by_header(block)`。模块入口走 `check_exercise(rows_by_header)`，再由自测生成并传入前面看到的同一个 `block`。先让 `限值` 的首条输出成为 `{"value": "≤ 120", "address": "B2"}`，再核对第二条的数值零、全空行被跳过，以及坏表头会报错。需要看已完成的完整输出时，在仓库根目录运行 `python -m tutorials.ingestion.solutions.lesson_03`。

完成 `rows_by_header(block)`。输入形状与上面的 `demo_table_block()` 相同。先比较 `rows` 和 `cell_addresses` 的行数。两个矩阵都为空时返回 `[]`。第一行是单层表头，列名必须是非空白字符串且互不重复。两张矩阵的每一行都应和表头同宽，重复或空白表头及形状不符都抛出 `ValueError`。

从第 2 行开始，按列名索引该行的值和地址，保留 `source.sheet`。保留行序、数值零和部分空格的 `None`。整行所有值均为 `None` 时跳过。返回上面的格式并保留原输入块。 [练习模板](../exercises/lesson_03.py)

## 测试与验收

| 测试 | 核对内容 | 工程理由 |
| --- | --- | --- |
| 四种格式定位 | TXT 的第 4–5 行、Word 的第 3 块、PDF 的第 1–2 页、Excel 的 `B2` 均可回查 | 坐标使人工核对能够落到原文的准确位置。 |
| 值与坐标逐格对齐 | 比较两条完整输出，核对 `0`、部分 `None` 和全空行 | 表格中的零、缺失值和占位行有不同业务含义。 |
| 坏表头与矩阵形状 | 重复、空白和非字符串列名触发错误。行数不足或列宽变化也应触发错误 | 可防止字典键覆盖或行列错配。 |
| 空表与输入保护 | 空矩阵返回空列表，转换前后输入块内容一致 | 原解析块仍可供后续查证或重跑。 |

第一条命令验证你自己的函数。尚未完成时会提示 `请完成 rows_by_header`，完成后应打印 `第 03 课练习通过`。第二条命令用同一套检查验证参考实现，同时验证解析示例。可选解析依赖缺失时，对应解析测试会标记为跳过。 [验收测试](../tests/test_lessons_01_03.py)

```console
python -m tutorials.ingestion.exercises.lesson_03
python -m unittest tutorials.ingestion.tests.test_lessons_01_03 -v
```

独立完成后，可执行 `python -m tutorials.ingestion.solutions.lesson_03` 检查完整输出。 [参考答案](../solutions/lesson_03.py)

## 综合任务

模拟另一张从 `D4` 开始的工作表「复核」。将列换成「单位、指标、限值」顺序，写一行模拟数据和对应地址。复用 `rows_by_header()` 输出该行，再写一条测试证明「限值」仍能根据列名定位到正确的原表地址。

## 常见错误与排查

- TXT 的最后一段丢失时，检查循环读到文件末尾后是否写出了剩余段落。
- Word 的段落与表格位置互换时，检查是否分别遍历了两个列表。原件中的相对位置可以通过 `iter_inner_content()` 检查。
- PDF 输出为空或顺序错乱时，先用页码打开原件，核查原生文本层、栏布局与表格。
- XLSX 中 `B2` 被放在错误的列名下时，先比较两张矩阵的列宽，再检查是否在两张矩阵中都跳过了第一行。
- `data_only=True` 只能读取已有的 Excel 公式缓存，可能得到 `None`。教学示例保留公式字符串，数值使用前需要验证。

## 面试问题

1. PDF 具有文本层，数字和比较符号的提取顺序仍然错误。如何定位并阻止错误值进入索引？
2. 为什么 Excel 表格既要保存值和公式状态，也要保存工作表及坐标？
3. 用什么测试可以证明表头列顺序变化后，字段仍对应原始单元格？

## 正式项目对照

- `parsers.parse()` 按后缀分发，返回 `ParsedDocument(blocks, issues)`。`ParsedBlock` 保存正文、层级、原文范围和可选表格。 [解析分发](../../../src/ingest/parsers/__init__.py#L14) · [块与问题模型](../../../src/ingest/models.py#L25)
- `text.parse_text()` 支持 TXT 和 Markdown，记录标题、代码、列表和管道表格的原文行范围。`word.parse_docx()` 和 `_parse_body()` 额外处理标题级别、表头配置、脚注和表格备注。 [TXT/Markdown](../../../src/ingest/parsers/text.py#L145) · [DOCX](../../../src/ingest/parsers/word.py#L209)
- `pdf.parse_pdf()` 保留页码与区域，对需要 OCR 的页面通过 `_read_ocr()` 记录置信度及复核信息。`workbook.parse_xlsx()` 可配置范围和表头，并保存单元格合并来源、公式和缓存状态。 [PDF](../../../src/ingest/parsers/pdf.py#L280) · [OCR 复核](../../../src/ingest/parsers/pdf.py#L92) · [XLSX](../../../src/ingest/parsers/workbook.py#L57)
- 下一课为这组解析函数设计统一入口，并处理未知后缀和解析失败。 [第 04 课](04-dispatcher.md)
