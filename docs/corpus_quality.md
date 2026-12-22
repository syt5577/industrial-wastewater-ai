# 工业规程入库语料质量检查

在仓库根目录使用现有的本地入库配置运行。只检查原生正文和表格时，可以用多模态 `warn` 模式，并保持 `[multimodal.ocr]` 和 `[multimodal.vlm]` 的 `enabled = false`。如果本地配置另外启用了 PDF OCR，需要同时关闭 `[ocr]`。沿用现有的文件审批设置。

```sh
python -m src.ingest plan --config config/ingestion.multimodal.local.toml
python -m src.ingest run --config config/ingestion.multimodal.local.toml
```

1. 查看运行结果的 `report_file`。在报告的 `statistics.docx_toc_removed_blocks` 和 `docx_toc_uncertain_groups` 查看规模，在各来源的 `issues` 下查看 `docx_toc_removed` 或 `docx_toc_uncertain` 及原文段落和块序号。命中缓存时也会统计原有识别结果。
2. 从输出目录的 `CURRENT` 取得快照号，打开 `snapshots/<快照号>/child_chunks.jsonl`。核对 `metadata.table_caption`、`metadata.source_spans` 和 `table.title_source`，再用单元格的 `source` 核对原表行列。确认续块保留相同表头，且各数据行的原文位置没有重复或跳过。
3. Word、PDF、XLSX 会因处理指纹升级自动重跑。旧快照仍可按原快照号读取。显式绑定旧 `chunk_id` 的资料若出现锚点或内容摘要冲突，需要按现有流程核验映射。

## 合成样例的实际结果

同一份合成 Word 使用每块一行数据的配置。输入包含 `目录` 及三条带尾部页码的目录项，随后是 `质量标准` 章节、紧邻表格的 `（1）污水处理装置进水指标`、原生 Word 表头和两条数据。基线生成 4 个子块，其中目录和表格标题各占 1 个。升级后 CLI 报告排除 4 个目录原文块，发布 1 个父块、2 个子块，`api_calls = 0`。

| 位置 | 修改前 | 修改后 |
| --- | --- | --- |
| 目录 | 三条目录和目录标题进入检索 | 从语料排除。报告保留每条的原始位置 |
| 表格标题 | 独立成块，表格块只带章节名 `质量标准` | 两个表格块均携带原文标题并可追溯到标题段落 |
| 第二个表格块 | 已有 `项目 \| 限值`。数据为 `P-00I \| ≥ 13.0 mg/L` | 保留同一表头和原始数据，同时携带 `（1）污水处理装置进水指标` |
| 无法确认首行是表头的 PDF 或 XLSX | 默认提取首行为表头 | 警告并把首行保留为原始数据行 |

该 Word 的第二个表格子块实际正文如下。标题文本也是 `metadata.table_caption` 的值。

```text
质量标准

（1）污水处理装置进水指标
项目 | 限值
P-00I | ≥ 13.0 mg/L
```

## 原因和处理规则

- Word 解析此前先按标题样式建立章节，目录里的条目和标题也可能进入章节。现在优先识别原生 TOC 字段、样式及原生目录内容控件。普通段落至少需要三条连续、符合编号和页码模式的条目，还须与目录标题相邻，或者出现在文档开头且编号层级和顺序吻合。混有对象、字段未闭合等不确定内容保留并警告。
- Word 表格原先主要沿用章节名，独立题注仍作为正文段落保留。现在确认的紧邻题注、表号标题和独立业务标题会随表格发布，保存原始段落位置。带操作口吻的正文、隔开一段的标题和真实章节标题按正文处理。
- 切片器原本已能重复展示确认过的表头。现在解析端优先使用 Word 原生表头、XLSX 原生表格信息或显式 `header_rows`。PDF 和普通 XLSX 只有在首行列名符合有限的常见标签条件时才自动确认单行表头。完整表头、标题和表注均计入原有长度限制，无法安全拆分时继续报告 `ATOMIC_CHUNK_TOO_LONG`。

自定义 Word 目录样式、非连续仿目录、标题与表格之间有空段或图形，以及未标记的复杂合并表头仍可能需要人工检查。当前业务标题识别限定在 Word。遇到未确认的多级表头，可以按来源配置显式行数。Word 使用 `[documents."规程.docx".parser_options.tables."1"]` 下的 `header_rows = 2`。XLSX 在区域规则或文件级解析选项下设置 `header_rows`。PDF 用文件级解析选项 `table_header_rows`。

运行回归测试使用 `python -m pytest -q tests/ingestion`。新增合成测试覆盖目录识别与保留分支、标题位置、多行表头与数据行完整性、无表头警告、长度限制、缓存重算及原件和快照保留。 [合成测试](../tests/ingestion/test_corpus_quality.py) · [入库配置说明](ingestion.md)
