# 正式项目阅读地图

核对基线为 `codex/rag-data-ingestion` 的 `725263a`。课程示例放在 `tutorials/ingestion/`，使用虚构原件，还原同一条数据链路上的主要接口。读完每课先运行教学代码，再沿下表找到它在正式分支里的位置。 [核对提交](https://github.com/syt5577/industrial-wastewater-ai/commit/725263affa894aa5f8a3d3541324bae423e2a474)

## 项目全貌

| 路径 | 职责与关键入口 | 对应源码 |
| --- | --- | --- |
| 页面与路由 | Streamlit 用 `render_rag()`、`render_price()`、`render_contract()` 组织三类操作。页面经 `call_api()` 调 `/agent`，后端按 `business_type` 分派。FastAPI 的 `lifespan()` 初始化资源，`/ask` 和 `/price` 也可独立调用。 | [app.py](../../app.py) · [api.py](../../api.py) · [buesiness_router.py](../../src/buesiness_router.py) |
| 知识库问答 | `main.load_retrieval_resources()` 装载语料并构建索引。Jieba + BM25 查关键词，FAISS 查向量，`rrf_fusion()` 按子块 ID 和名次融合两路候选，`rag_answer()` 负责改写问题、检索、拼接上下文、生成回答。 | [main.py](../../main.py) · [retrieval.py](../../src/retrieval.py) · [fusion.py](../../src/fusion.py) · [rag.py](../../src/rag.py) |
| 报价 | `pricing_agent()` 连接模型与报价工具，`analyze_wastewater_price()` 处理水质指标、规则估价与历史数据。后端从报价历史工作簿的 `price_history` 工作表加载数据。这是独立的业务数据流程。 | [agent.py](../../src/agent.py) · [tools.py](../../src/tools.py) · [pricing.py](../../src/pricing.py) |
| 合同 | `contract_handler()` 支持提取、检查、生成，`generate_contract()` 将参数填入 Word 模板，生成文件可经 `/download/{file_name}` 下载。合同审核模块保留独立实现，`/contract-review` 路由及对应页面代码处于注释中。 | [api.py](../../api.py) · [contract_extract.py](../../src/contract_extract.py) · [contract_flow.py](../../src/contract_flow.py) · [generate_tanker_contract.py](../../src/generate_tanker_contract.py) · [contract_review.py](../../src/contract_review.py) |
| 评估与实验 | `evaluate.py --eval-data` 可切换标注集。评估复用所选检索资源，报告缺失标签，并使用 Hit@3 和 MRR@3。Notebook 和旧处理数据提供演进背景。 | [evaluate.py](../../evaluate.py) · [evaluation.py](../../src/evaluation.py) · [评估样本目录](../../data/eval) |

## 从原件追到答案

```mermaid
flowchart TD
    A["获准原件、配置、可选 Inventory"] --> B["发现文件与登记身份"]
    B --> C["按格式解析，记录位置和问题"]
    C --> D["按章节、段落或表格组织父子块"]
    D --> E["校验、复用缓存、发布快照"]
    E --> F["CURRENT 选定只读快照"]
    F --> G["同一批子块构建 BM25 和 FAISS"]
    G --> H["RRF 融合子块"]
    H --> I["可选父块补充，保留子块引用"]
```

### 离线入库

| 环节 | 已实现行为 | 定位入口 |
| --- | --- | --- |
| 运行与配置 | `plan` 只报告扫描和处理判断，`run` 运行增量处理，`retry` 可指定要重跑的文档。原件和输出树分开；未放行的原件保留为待审。 | [`main()`](../../src/ingest/__main__.py) · [`load_settings()`](../../src/ingest/config.py) · [`run()`](../../src/ingest/pipeline.py) |
| 扫描、清单和元数据 | 忽略隐藏、Office 锁文件和链接。可读 WorkBuddy 的 `File_Inventory` 工作表并校验原件哈希。相同字节可以触发重复提示；符合条件的移动情况可以续用身份。元数据保留来源、适用范围和生效信息。 | [`discover()`、`hash_file()`](../../src/ingest/inventory.py) · [`normalize_source()`、`active_on()`](../../src/ingest/normalize.py) |
| 解析 | 根据扩展名分派。输出 `ParsedDocument`，它包含带类型、标题路径、正文、表结构与来源范围的 `ParsedBlock`，以及独立记录的 `Issue`。PDF 逐页读取；DOCX 按文档顺序读取段落与表格；XLSX 保留工作表、单元格和配置区间；TXT 与 Markdown 记录原始行号。 | [解析分派 `parse()`](../../src/ingest/parsers/__init__.py) · [模型](../../src/ingest/models.py) · [解析器目录](../../src/ingest/parsers) |
| 保真切片 | 可选 `structure`、`paragraph`、`fixed`，部分工况、操作单元和表格通过保护规则保留。表格子块携带表头和来源位置。简化练习与实际数据结构的关键差异是，正式记录同时保留检索正文和结构化表数据。 | [`make_chunks()`、`_table_groups()`、`_record()`](../../src/ingest/chunking.py) |
| 三层身份 | `doc_id` 表示持续存在的业务文档；`revision_id` 结合 `doc_id` 和源文件哈希；`parent_id`、`chunk_id` 绑定版本、类型、来源锚点与块正文指纹。已有编号可通过匹配锚点和正文哈希复用。 | [`discover()`](../../src/ingest/inventory.py) · [`normalize_source()`](../../src/ingest/normalize.py) · [`_record()`、`_apply_legacy_ids()`](../../src/ingest/chunking.py) |
| 增量、质量与发布 | 处理指纹覆盖元数据、解析版本、规则和历史映射。有效缓存通过载荷校验后才复用。校验覆盖空块、重号、父子关系、版本一致性、授权及定位。快照存三份 JSONL 和清单，完整后替换 `CURRENT` 指针，运行报告单独保存。 | [`_processing_key()`、`_process_run()`](../../src/ingest/pipeline.py) · [`validate_corpus()`](../../src/ingest/validate.py) · [`read_cached()`、`publish_snapshot()`](../../src/ingest/publish.py) |

### 检索如何消费快照

1. `RAG_INGEST_ROOT` 选择正式快照模式。这个模式先校验清单、文件摘要、父子关联和授权，再把子块转换为 LangChain 的 `Document`。每份语料需有外部模型授权，同时由运行环境显式启用。默认模式走原有 `data/processed/`。 [`load_retrieval_resources()`](../../main.py) · [`load_ingestion_snapshot()`](../../src/loader.py)
2. 同一份有序子块供两路索引。FAISS 缓存指纹同时纳入子块摘要及向量配置。练习用本地示例解释接入与排序，正式入口按当前模型配置调用 Embedding。 [`load_or_build_snapshot_index()`](../../src/indexing.py) · [`build_bm25()`、`build_faiss()`](../../src/retrieval.py)
3. RRF 融合结果保留子块引用。设 `RAG_PARENT_CONTEXT=1` 可在字符预算内补充父块，父块内容来自同一快照。出现版本切换、暂停标记或过期时，已加载的快照会在检索入口被拒绝，服务端可返回 503；更新运行快照需重启 worker。 [`SnapshotDocuments.assert_current()`](../../src/loader.py) · [`build_context()`、`rag_answer()`](../../src/rag.py) · [`ingestion_unavailable()`](../../api.py)

## 能力与验证边界

| 边界 | 当前状态 |
| --- | --- |
| 已由代码实现 | 支持 TXT、Markdown、DOCX、XLSX、PDF 与可选本地 Tesseract。OCR 识别文本的人工复核与源 PDF、页码及识别文本摘要关联。复杂扫描表格仍需额外结构化来源或人工复核，XLSX 未核验的公式缓存会报告问题。 |
| 工程边界 | 文件快照配有发布锁、校验和及撤回标记。仓库本次实现采用单写入者与本地文件；跨机器部署、高可用切换和自动分发属于后续工程选择。 |
| 已验证的样本 | 此分支的实现验收使用合成样本、本地测试 Embedding 和英文 OCR。Windows x64、macOS ARM64 依赖曾完成解析；原生运行与中文 OCR 仍待实测。 |
| 现场尚待核验 | 实际 WorkBuddy 工作簿及获准业务原件、旧编号与原始文件的对应关系、业务检索指标及线上模型效果。教程的青禾一号厂样本仅用于学习。 |

正式配置与现场限制见 [入库操作说明](../../docs/ingestion.md) 和 [实现记录](https://github.com/syt5577/industrial-wastewater-ai/pull/1)。
