# 企业文档入库排查

在仓库根目录运行。把配置中的原件和输出指向本机受控目录，保留已有的逐份审批。入库用 Python 3.11 或 3.12。

```sh
python -m pip install -r requirements-ingestion.txt
python -m src.ingest diagnose --config config/ingestion.batch01.local.toml
python -m src.ingest diagnose --config config/ingestion.batch01.local.toml --doc-id DEMO-01
python -m src.ingest diagnose --config config/ingestion.batch01.local.toml --failed-only
```

终端显示中文汇总和报告位置。打开输出目录下 `diagnostics/*.json`，按 `sources[].issues[]` 查看 `processing_stage`、`error_code`、`location` 和 `suggested_action`。指定编号和 `--failed-only` 可以合用，取两者的交集。失败筛选使用输出目录的最近一次 `run` 或 `retry` 报告，筛选时重新检查审批和有效日期。诊断离线重跑解析、切片和校验，跳过 OCR、VLM 与既有缓存。它只写独立诊断 JSON。原件、审批、正式及实验指针都保持原状。扫描页和依赖识别的资料在这里会暴露其缺项，实际可发布性还需查正式配置的处理报告。

终端摘要不含原文、标题路径和任意异常字符串。已知的 OOXML 包成员或关系 ID 缺失会直接指出。还需要异常堆栈时，加 `--debug`，并在本地查看报告里的 `debug_traces`。调试报告可能含有原文预览、原件路径或敏感异常信息。文件留在受控目录，分享前先脱敏。

| 看到的问题 | 处理方式 |
| --- | --- |
| `docx_unsupported_content` 且位置含 `embedded_object` | 按 `block`、`paragraph` 或表格坐标打开 Word，核对 `objects[].prog_id`、对象类型和预览状态。只有确认缺少对象本体的语料仍适合此次用途，才对该文件启用 `warn`。 |
| `docx_body_element`、`docx_cell_element` 或 `docx_inline_element` | 查看 `xml_tag`、`xml_namespace`。有 `xml_path` 时，从 Word 正文的顶层块起逐级按 1 开始定位 XML 子元素。将结构脱敏后再补解析器测试。 |
| `docx_unsupported_content` 且标签是修订或公式 | 检查原始版本。需由资料所有者确认最终文本或提供可解析替代件。对象策略对这些错误没有影响。 |
| `docx_table_header_invalid` | 看指定表的原始行数，并在对应表格配置 `header_rows`。已有显式配置仍优先。 |
| `pdf_ocr_required`、`xlsx_disjoint_rows` 或 `xlsx_formula_cache_unverified` | 对照报告的页码、原生文本、Sheet、范围或单元格，沿用扫描复核、表格区域和公式缓存核准流程。 |

Word 解析以前会把嵌入对象与修订一起阻断，普通正文内容控件也没有经过段落和表格解析。现在先识别并记录对象元数据，再检查包内图像关系。遇到支持的光栅预览会交回既有图片流程。OLE 本体始终未解析，包外关系只记录状态。内容控件内的正常正文和表格按原顺序读取，简单域使用文件保存的显示值。纯排版标记和目录有各自的报告统计。行级或单元格级控件包装、未知结构及修订仍需人工复核。预览存在也无法代替对 CAD 或其他原对象的验收。

### 定位超长切片

针对 `ATOMIC_CHUNK_TOO_LONG`，在诊断报告的 `location` 中比较 `actual_chars` 和 `max_chars`。前者按最终子块计算，含标题、元数据前缀和换行。后者是文档类型配置覆盖后的实际限制。用 `content_type`、`heading_path`、`source_spans` 回查段落、表格和数据行。仅在 `diagnose --debug` 时，同一位置才会附上 `preview`，即最终子块的前 200 个字符。

表格的 `table_char_counts` 将实际字符数分为 `header_chars`（完整表头）、`data_row_chars`（本子块的数据行）和 `repeated_context_chars`（章节与范围前缀、引导句、表名、题注、表注及各部分之间的分隔符）。组内换行计入对应组，三项之和等于 `actual_chars`。

超长表格的 `table_source` 记录原表编号或所在范围。`table_rows` 逐行记录原始行号、渲染字符数、重复展开时的字符数、合并来源和实际节省的字符数。`protected_row_groups` 列出原始行范围、原有的禁拆边界及可确认的纵向合并原因。先看 `table_overflow_reason`，再用原文核对下列情况。

| 值 | 如何核对 |
| --- | --- |
| `single_data_row` | 看该行即使独立成块是否仍超限；检查单元格原文及其列位置。 |
| `protected_row_group` | 查合并范围内的连续行，看是否必须作为一组保留。 |
| `repeated_context` | 比较表头和上下文的合计长度与有效上限。 |

普通长段优先按段落、列表项和句子组织，必要时使用普通叙述里的分句或词边界。工艺指标、异常条件、处置和安全要求按可识别的语义关系合组。段内来源偏移按规范化换行后的原文计算。父块仍保留完整上下文。表格子块保留完整表头，只有同一子块可定位原始合并格且文本完全一致时，才用带原始行列号的引用替代冗长的重复显示。结构化表数据及合并关系保留。确实无法安全切开的段、行或行组继续报告超限。

切片修订会触发重新处理。已有快照可继续回查。新子块的锚点可能变化，若报告旧 `chunk_id` 映射冲突，按原有流程核对新来源位置和内容摘要。

## 配置及 Windows 执行

将以下内容存为 `config/ingestion.batch01.local.toml`。把示例文件和编号改成实际已批准的来源。该配置默认严格发布，只给已核对的示例文件放行 OLE 警告。两个开关可独立切换。

```toml
[ingestion]
raw_dir = "../data/raw"
output_dir = "../data/ingestion"
approve_unlisted = false
archive_originals = false
publish_policy = "strict"

[parsers.docx]
embedded_object_policy = "strict"

[documents."demo.docx"]
doc_id = "DEMO-01"
approval_status = "approved"

[documents."demo.docx".metadata]
external_api_approved = false

[documents."demo.docx".parser_options]
embedded_object_policy = "warn"

# 确认第 9 个表格确有 1 行表头时再启用
# [documents."demo.docx".parser_options.tables."9"]
# header_rows = 1

[multimodal]
enabled = true
mode = "warn"

[multimodal.ocr]
enabled = false

[multimodal.vlm]
enabled = false
```

Windows PowerShell 从仓库根目录执行。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ingestion.txt
.\.venv\Scripts\python.exe -m src.ingest diagnose --config config/ingestion.batch01.local.toml
.\.venv\Scripts\python.exe -m src.ingest plan --config config/ingestion.batch01.local.toml
.\.venv\Scripts\python.exe -m src.ingest run --config config/ingestion.batch01.local.toml
```

macOS 可以用 `python3 -m venv .venv` 和 `source .venv/bin/activate`，然后用同样的 `python -m src.ingest …` 命令。DOCX 解析版本升级会让旧 Word 缓存失效。切换 OLE 策略也会改变处理指纹。

## 实验发布

将 `publish_policy` 显式设为 `"partial"` 后运行 `run`。建议给 PoC 配置独立的受控输出目录。即使用现有输出目录，实验发布也只更新 `CURRENT_PARTIAL`，正式服务继续读取 `CURRENT`。实验报告和快照 manifest 含发布状态、成功及失败数量、排除及未审批数量、失败文档编号和原因。若实验快照已经生成但仍有文件失败，`ok = false`、CLI 退出码为 1，且 `publication_status = "partial"`。所有外部授权检查和正式快照的安全停用机制仍然生效。

全局身份冲突、来源异常、父子引用错误或快照损坏会阻止实验发布。没有合格文档时也不会发布。失败的新版本不会用旧版填充。没有发布新快照时，原实验指针仍指向上一代，应以本次报告为准。生产服务继续使用经过完整验收的正式快照。

## 人工验收清单

- 在真实资料上先执行 `diagnose --failed-only`，核对原先的未知 XML 结构。合成测试覆盖了 OLE、内容控件、书签、修订和未知标签，各真实文件的标签仍需现场确认。
- 按对象所在段落核对前后正文、设备编号、单位和数值。合并表、无预览和不支持的格式也应显示原文位置，并在处理报告看到 `content_incomplete` 与对象计数。
- 核对导入后的目录统计、表格标题、完整表头和父子引用。重跑同一配置验证缓存，切换 OLE 策略后检查受影响文件重新处理。
- 实验发布时抽查快照文档清单，确认失败、待批、撤回资料均未进入该代，并核对正式 `CURRENT` 原值。
- 对照处理报告区分原生兼容性问题和仍需复核的扫描 PDF、半结构化 Excel 或未核准的公式缓存。
