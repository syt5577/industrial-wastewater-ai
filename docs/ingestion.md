# 文档入库操作说明

在仓库根目录用 Python 3.11 或 3.12 运行。可先创建虚拟环境，再安装解析依赖。CLI 和文件处理过程可离线执行。

```console
python -m pip install -r requirements-ingestion.txt
python -m src.ingest plan --config config/ingestion.local.toml
python -m src.ingest run --config config/ingestion.local.toml
python -m src.ingest retry --config config/ingestion.local.toml --doc-id F002
```

复制 `config/ingestion.example.toml` 为 `config/ingestion.local.toml`，填写原件和输出目录。相对路径从配置文件所在目录解析，原件和输出目录分开。Output 可能含正文、业务元数据、缓存和历史原件，应存放在获准的本地目录。需要保留每一代原始字节时，可以启用 `archive_originals`。归档使用 SHA-256 定位并校验复制结果。也可在文档 metadata 中填写受控历史原件的 `source_archive_ref`。

`plan` 扫描和比对哈希，将处理计划写到标准输出。`run` 处理新文件或变化文件，复用成功缓存，每次运行在 `runs/<run_id>/processing_report.json` 写报告。`retry` 无编号时会重新尝试上次无有效缓存的候选，也可用重复的 `--doc-id` 强制重跑指定文档。发布前校验全体有效文档。锁目录 `.ingestion.lock` 只在运行时存在，若进程被系统强制结束，可先确认没有写入进程再删除遗留锁目录。

## 授权、盘点和版本

- 在 `[documents."相对路径"]` 设置 `approval_status = "approved"`。其他状态为 `pending`、`excluded` 或 `withdrawn`。受控试验目录可以设置 `approve_unlisted = true` 来批准清单外、非高敏的文件。Inventoried 文档使用逐份审批。
- 可指定 WorkBuddy 工作簿的 `File_Inventory`。至少需要 `file_id`、`original_name`、`relative_path`、`sha256` 四列。工作簿和原件哈希不一致时会报告，发布前需核准新的盘点数据。盘点 ID 带工作簿哈希保存，旧业务 ID 在校验路径和哈希后单独配置为 `doc_id`。
- 同一位置的修订版沿用 `doc_id`，每次字节变化有新的 `revision_id`。同一 `doc_id` 在此次扫描中对应一个来源路径。历史原件可放在原件扫描目录以外的受控归档，旧快照保留。配置 `effective_date` 和 `expiry_date` 可限定有效区间，失效日期包含当日。当来源缺失时恢复原件或明确设置撤回，已撤回标准从生效语料移除。
- 直接用于业务判定的标准可标为 `acceptance_standard`、`discharge_standard`、`process_standard`、`pricing_standard`、`contract_standard` 或 `technical_standard`。这些类型需要 `standard_ref`、`limit_basis`、`effective_date` 以及 `plant` 或 `scope`。
- 旧 `chunk_id` 迁移需先人工校验旧内容与原件出处。在首轮试点输出的 `child_chunks.jsonl` 取得 `source_anchor` 和 `content_sha256`，然后用以下结构登记。锚点消失或内容指纹不一致会报告冲突。

```toml
[documents."接收标准.docx".legacy_chunks."<source_anchor>"]
chunk_id = "F002_C016"
content_sha256 = "<content_sha256>"
```

## 调整解析与切片

- DOCX 表头不明确时使用 `[documents."文件.docx".parser_options.tables."1"]` 设置 `header_rows`，表编号从 1 起。
- XLSX 表格较复杂时给出 Sheet 和明确区域，可记录多级表头、表名、注释。原件中的公式和已有缓存值分别留痕，缺少缓存或未核准缓存时进入复核。
- PDF 默认逐页读取文本层，并尽量保存表格位置。OCR 可启用本机 Tesseract，需安装对应语言包。与原页核对 OCR 文本、数值和单位后，在文档配置中将页码绑定到报告里的 `ocr_review_sha256`。原始 PDF 或识别结果变化时会要求重新核对。复杂扫描表格需要另外复核或补充结构化来源。
- 切片策略在 `[chunking]` 或 `[chunking.profiles.sop]` 等文档类型配置，选项为 `structure`、`paragraph`、`fixed`。普通长文本支持边界切分，工艺数值、风险操作及表格按保护单元保留。块过长且无法安全拆分时会报告。

```toml
[[documents."检验表.xlsx".parser_options.regions]]
sheet = "水质"
range = "A1:F24"
header_rows = 2
title = "接收前水质检验"
```

```toml
[documents."扫描件.pdf".parser_options.ocr_reviewed_pages]
"1" = "<ocr_review_sha256>"
```

## 检索切换与校验

每个成功发布的 `snapshots/<snapshot_id>/` 内有 `documents.jsonl`、`parent_chunks.jsonl`、`child_chunks.jsonl` 和 `manifest.json`。`CURRENT` 指向当前一代。历史快照保持可回查。父块用于后续上下文扩展，索引使用子块。

配置 `RAG_INGEST_ROOT` 指向 Ingestion 输出目录。现有服务连接外部 Embedding 和问答模型，只有在授权覆盖两项用途后，才设置 `RAG_ALLOW_EXTERNAL_API=1` 并为本次有效语料中的每份文档设置 `external_api_approved = true`。未设置 `RAG_INGEST_ROOT` 时，服务和评估使用原来的 `data/processed/`。如需补充上下文，可设 `RAG_PARENT_CONTEXT=1`，按预算加入完整父块，保留原子块引用。切换快照后需重启 API worker。语料过期、停止服务或代次落后时，RAG 请求返回 503。旧语料回退前应重新核对数据授权和有效期。

可通过 `python evaluate.py --eval-data <已标注的评估文件.json>` 评估所选语料和索引。新一代语料需核准有效的 `relevant_chunk_ids`，表格和标准问答应标注到具体出处。

测试可使用合成数据和内存 Embedding。运行 `python -m pytest tests/ingestion`，其中检索集成测试需要项目现有的 LangChain、FAISS 和 BM25 依赖。PDF 测试样本由 `reportlab` 生成。
