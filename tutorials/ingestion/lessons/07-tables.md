# 第 07 课 · 按业务行组切片表格

## 企业问题与本课目标

青禾一号厂的虚构接收表中，操作人员要同时查到指标、比较符、限值、单位和适用条件。只召回「120」无法判断它的含义。**本课要把一张表切成能独立检索、且能回查原行的业务行组。** `COD ≤ 120 mg/L` 是教学数据。

前置知识是列表切片、字典和从零开始的索引。先完成第 06 课的文字切片；如需复习表格解析，可回看第 03 课。 [文字切片](06-chunking.md) · [原件解析](03-formats.md)

- **A级 · 理解、修改和调试**　每次输出完整的数据行，并带上表头、适用注释和位置。
- **B级 · 理解设计并能阅读和调用**　能说明零基右开区间与工作表行号的换算，能移动切口以保住受保护行组。
- **C级 · 了解即可**　知道实际表格可能有多级表头、公式、合并单元格及页内坐标。

## 跟着数据走

工艺表里不同采样点可能共用指标名，各块需要带上表头和适用条件，才能解释数值。本课从 [examples/lesson_07.py](../examples/lesson_07.py) 的 `SAMPLE_TABLE` 取输入。它预先将表头放进 `headers`，让 `rows` 只保留数据行。第 03 课的解析块则把表头存在 `rows[0]`。本课入口把示例表交给 `chunk_table()`，由 `render_table_chunk()` 生成 `page_content` 和带行号的 `metadata`。打印的首块对应第 2 行，仍包含 `COD | ≤ | 120 | mg/L | 常规接收`。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_07`。

## 输入、字段与预期输出

示例在内存中构造 `SAMPLE_TABLE`。标题是「青禾一号厂来水限值（教学）」，来源文件是 `青禾教学台账.xlsx`，工作表是「接收标准」。`header_row` 是 1，`note_row` 是 5，`note` 是「仅适用于本教学示例的常规接收批次。」从第 2 行起的三行组成 `rows`，表头列作为 `headers`。

| 工作表行 | 指标 | 比较符 | 限值 | 单位 | 适用条件 |
| --- | --- | --- | --- | --- | --- |
| 2 | COD | ≤ | 120 | mg/L | 常规接收 |
| 3 | 水样 | — | 留样 | — | 复核前 |
| 4 | 记录 | — | 归档 | — | 复核后 |

使用 `rows_per_chunk=1` 时，每块含一条数据行。第一个块的完整形状如下，其余两块更新内容和行号。

```json
{
  "page_content": "青禾一号厂来水限值（教学）\n指标 | 比较符 | 限值 | 单位 | 适用条件\nCOD | ≤ | 120 | mg/L | 常规接收\n注：仅适用于本教学示例的常规接收批次。",
  "metadata": {
    "content_type": "table",
    "source_file": "青禾教学台账.xlsx",
    "sheet": "接收标准",
    "header_row": 1,
    "row_start": 2,
    "row_end": 2,
    "note_row": 5
  }
}
```

独立练习使用同一张表，新增 `keep_with_previous={3}`。它表示工作表第 3 行必须与第 2 行同块。`rows_per_chunk=1` 此时是常规目标，允许合并后暂时超过。预期两个块的起止行是 `[(2, 3), (4, 4)]`，其元数据形状与示例一致。

## 从最小实现到完整示例

1. 用 `" | ".join(row)` 将一行的五列放回同一条文本。先观察比较符和单位是否仍在这一行。
2. 用下面三行换算数据位置。`stop` 是切片的右边界，已经指向下一行的位置。`header_row + stop` 得到当前块最后一个实际数据行，下一块则从 `header_row + 1 + stop` 开始。

   ```python
   header_row, start, stop = 1, 0, 1
   row_start, row_end = header_row + 1 + start, header_row + stop
   print(row_start, row_end)  # 2 2
   ```

3. 运行完整示例。`chunk_table()` 给出每个区间，`render_table_chunk()` 把标题、表头、数据与可选注释合起来，同时写下文件、Sheet 与行号。把 `rows_per_chunk` 从 1 改成 2，再观察行号如何变化。 [示例源码](../examples/lesson_07.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_07
   ```

   程序先输出 `子块数：3`，再输出第一块正文，最后显示 `数据定位：接收标准 第 2 行`。

## 独立练习

编辑 [exercises/lesson_07.py](../exercises/lesson_07.py) 的 `chunk_table_preserving_groups(table, rows_per_chunk, keep_with_previous)`。自测复制 `SAMPLE_TABLE`，首次调用带入目标行数 1 和 `{3}`，期望两块的起止行分别是 `(2, 3)` 和 `(4, 4)`。先单步查看第一个切口的工作表行号，再核对块中的表头与注释。

在练习文件补全 `chunk_table_preserving_groups(table, rows_per_chunk, keep_with_previous)`。已有的 `render_table_chunk(table, start, stop)` 接收从零开始、右侧不包含的行区间。按下列步骤写出切分逻辑。 [练习模板](../exercises/lesson_07.py)

1. 从 `start=0` 算常规右边界 `stop=1`。下一个块若从此处开始，其工作表行号是 `1 + 1 + 1 = 3`。
2. 因为 `3` 在保护集合里，将 `stop` 移到 `2`。右侧下一行是 `4`，允许切分，此时输出的工作表闭区间是 `(2, 3)`。
3. 用前一个 `stop` 开始下一轮。表尾应输出最后一块 `(4, 4)`。输入表内容或顺序保持原样。
4. 空数据行配空保护集时返回 `[]`。`rows_per_chunk <= 0`、保护第一条数据行和保护表外行都抛出 `ValueError`。

## 测试与验收

| 测试组 | 检查结果 | 企业工程理由 |
| --- | --- | --- |
| 业务字段与来源 | COD 行含五列，每块带表头与适用注释，原行可回查。 | 单独命中一块时，仍能解释该限值的口径。 |
| 保护边界 | `header_row=1`、保护 `{3}` 得到 `[(2, 3), (4, 4)]`；`header_row=5`、保护 `{7, 8}` 得到 `[(6, 8)]`。 | 移动或重排表头后，同组数据仍在一起。 |
| 空表与非法边界 | 空表无产物，非正块长及无效受保护位置明确抛错。 | 避免生成误导性空块或回指不存在的行。 |

第一条检查学员补写的函数，未完成时会看到 `NotImplementedError`，通过时输出 `第 07 课练习通过`。第二条用同一组断言检查参考解答，并运行三个课的回归测试。 [本课测试](../tests/test_lessons_07_09.py)

```console
python -m tutorials.ingestion.exercises.lesson_07
python -m unittest tutorials.ingestion.tests.test_lessons_07_09 -v
```

完成后可运行 `python -m tutorials.ingestion.solutions.lesson_07` 对照 `[(2, 3), (4, 4)]`。 [参考答案](../solutions/lesson_07.py)

## 综合任务

把示例表头移到第 5 行，注释移到第 9 行，用 `rows_per_chunk=1` 和 `keep_with_previous={7, 8}` 重切。输出行号范围 `[(6, 8)]`。断言三条数据行各出现恰好一次，唯一产物仍带原表头和注释，其 `note_row` 为 9。下一课会用本课独立练习的两块结果构造一个父块。

## 常见错误与排查

- 只有「120」被索引时，检查是否在行内重新按字符切分，或渲染时是否漏掉比较符和单位。
- 第 3 行独立成块时，确认保护集合与预计切口使用同一种行号，按 `header_row + 1 + stop` 比较。
- 终点行偏了一位时，核对 `rows[start:stop]` 的末端不包含 `stop`。相邻两个合法块的结束行和开始行相差 1。

## 面试问题

1. 每个表格子块为什么要带表头和适用条件？给出只召回一个裸数值时的错误解释。
2. 合并单元格的行组超出行数目标时，怎样同时保证语义完整和发布大小限制？
3. 接收限值与告警限值写在同一张表时，如何保证命中后能分清标准口径及适用条件？

## 正式项目对照

- 教学模型假定一行表头和连续数据行。项目保留单元格坐标、显示格式、合并信息与公式缓存，遇到未校验的公式结果会记录问题。 [workbook.py · 区域解析](../../../src/ingest/parsers/workbook.py#L238) · [word.py · 表格解析](../../../src/ingest/parsers/word.py#L130)
- `_table_groups()` 结合行数与字符目标，根据合并行限制寻找合法切口。`make_chunks()` 在子块重复表头、注记和明确关联的邻近段落，保留 `source_spans`。过长的原子块进入质量报告。 [chunking.py · _table_groups / make_chunks](../../../src/ingest/chunking.py#L245)
- 从本课得到的 `page_content` 可以交给下一课的 `child_texts`。毕业项目已在表入库时接上这条路径。 [第 08 课](08-parent-child.md) · [capstone.py · 表格转子块](../capstone.py#L54)
