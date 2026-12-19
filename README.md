# Industrial Wastewater AI | 工业污水智能业务助手

> 面向工业污水处理业务的 AI 辅助应用，融合企业知识检索、规则报价和合同生成。

**当前分支：V1.1 开发与学习验证 · 包含 V1.0 业务模块、离线入库实现及 14 课教程 · 尚未进行企业生产环境验收**

## 开发进展与分支导航（2026-12-17）

| 分支 | 当前状态 |
| --- | --- |
| [main](https://github.com/syt5577/industrial-wastewater-ai/tree/main) | V1.0：知识检索、规则报价、合同生成的本地业务闭环 |
| [codex/rag-data-ingestion](https://github.com/syt5577/industrial-wastewater-ai/tree/codex/rag-data-ingestion) | V1.1 开发基线：离线文档入库、语料快照及检索接入，尚未合并至 main |
| [codex/ingestion-tutorial](https://github.com/syt5577/industrial-wastewater-ai/tree/codex/ingestion-tutorial) | 在入库基线上新增 14 课工程实践教程；当前学习与验证分支 |

### V1.1：从文档问答到可治理的检索语料

业务标准可能因厂区、版本、生效时间不同而变化；表格中的指标、单位、表头和原文位置也不能在切片时丢失。因此本阶段优先解决检索之前的数据质量与证据管理问题，而不是盲目增加 Agent 数量。

开发分支已包含以下实现（非 main 默认功能）：

| 工程环节 | 设计与实现 |
| --- | --- |
| 来源盘点与授权 | 文件扫描、相对路径、SHA-256、文档审批状态、盘点清单核对 |
| 多格式解析 | TXT、DOCX、PDF、XLSX；PDF 可选本机 OCR 并要求复核 |
| 元数据治理 | 文档身份、修订版本、厂区/范围、有效日期及业务标准字段校验 |
| 保真切片 | 结构、段落、固定长度策略；保护技术数值、单位、表格与风险操作，保留来源位置 |
| 父子文档 | 子块用于检索，按配置和字符预算补充父块上下文，保留子块引用 |
| 增量处理 | 基于文件内容、配置和解析版本等生成处理指纹，复用有效缓存，支持指定文档重跑 |
| 质量与发布 | 发布前全量校验、处理报告、写入锁、版本快照和 CURRENT 指针；异常时阻断不安全发布或服务 |
| 检索接入 | 可选择加载快照，复用 BM25、FAISS、Weighted RRF；索引按快照管理，保留旧语料加载方式 |

```mermaid
flowchart LR
    A[授权原件] --> B[扫描与版本识别]
    B --> C[解析与元数据规范化]
    C --> D[保真切片与父子关系]
    D --> E[质量校验]
    E --> F[语料快照]
    F --> G[BM25 / FAISS]
    G --> H[RRF 与证据上下文]
    H --> I[LLM 回答]
```

- [入库配置、运行与授权说明](https://github.com/syt5577/industrial-wastewater-ai/blob/codex/rag-data-ingestion/docs/ingestion.md)
- [14 课入库工程教程](https://github.com/syt5577/industrial-wastewater-ai/tree/codex/ingestion-tutorial/tutorials/ingestion)：使用虚构青禾一号厂资料，按讲义、示例、独立练习、参考答案、测试和毕业项目推进。覆盖文档建模、扫描解析、切片、版本、增量、校验、快照及检索。
- [教学衔接审查](https://github.com/syt5577/industrial-wastewater-ai/blob/codex/ingestion-tutorial/tutorials/ingestion/teaching-review.md)：修复讲义、示例与练习之间的数据结构和知识衔接问题。

本阶段仍需完成独立学习验收、授权真实语料试验、扩大评估集及与 V1.0 的完整业务回归。合成数据测试不代表企业生产环境验收，也不代表检索准确率或业务效率已经提升。

## 1. 项目背景

工业污水外委处理涉及客户准入、水质评估、报价、合同编制及后续业务执行。业务制度和操作经验分散在不同文档中，历史报价查询不便，合同编制也存在重复性工作。

本项目以实际外委污水业务为场景，探索如何将 LLM、RAG 与确定性业务规则结合，构建可运行、可测试、可扩展的 AI 应用，而非仅提供通用对话能力。系统输出仅供业务辅助参考，不能替代正式审批、生产评估和合同审核。

## 2. 核心功能

| 模块 | 实现能力 |
| --- | --- |
| RAG 知识库 | 自然语言查询业务制度、SOP、接收标准；基于检索证据生成带 Chunk ID 来源的回答，提示资料不足 |
| 智能报价 | Tool Calling 提取水质参数，按规则计算参考价格，匹配 Top 3 历史案例并展示指标覆盖率 |
| 智能合同 | LLM 结构化提取、表单补充、25 项必填字段检查、基础业务校验、人工确认、Word 模板填充与下载 |

## 3. 系统架构

```mermaid
flowchart TD
    U[用户] --> UI[Streamlit / app.py]
    UI -->|HTTP POST /agent| API[FastAPI / api.py]
    API --> SC[Pydantic 请求校验]
    SC --> RT[Business Router]
    RT --> R[RAG Handler]
    RT --> P[Pricing Handler]
    RT --> C[Contract Handler]
    R --> R1[Query Rewrite + BM25 + FAISS + Weighted RRF]
    R1 --> R2[Context + LLM 回答]
    P --> P1[LLM Tool Calling + Pricing Tool]
    P1 --> P2[规则价格 + 历史案例匹配]
    C --> C1[信息提取 / 参数校验 / Word 生成]
    R2 --> RES[JSON Response]
    P2 --> RES
    C1 --> RES
    RES --> UI
    UI -->|GET /download| D[Word 文件下载]
```

- 前端负责交互、请求组织、会话状态和结果展示。
- FastAPI 使用 `business_type` 将请求分发到独立 Handler；当前不是由 LLM 自主选择所有业务的多 Agent 系统。
- LLM 负责语言理解、结构化提取和回答组织；业务计算、字段校验和文档生成由 Python 执行。
- 后端启动时通过 `lifespan` 初始化 RAG 资源、历史报价数据及报价工具，并保存在 `app.state` 中供请求复用。

## 4. 核心技术实现

### 4.1 RAG：混合检索与证据问答

```text
原始问题 → Query Rewrite → BM25 / FAISS → Weighted RRF
        → Top-K Context → LLM 基于原始问题及证据生成回答
```

| 组件 | 实现 |
| --- | --- |
| 文档加载 | 预处理文档转为 LangChain Document，保留来源和 Chunk ID |
| Query Rewrite | 将口语问题改写为更适合业务文档检索的查询 |
| BM25 | jieba 中文分词 + BM25Okapi，召回 Top 10 |
| 向量检索 | BAAI/bge-m3 + FAISS，召回 Top 5 |
| Weighted RRF | 按排名融合去重，默认 BM25 权重 0.5、FAISS 权重 1.0、k=60，保留 Top 10 |
| Context | 取融合结果前 5 条，拼接来源、Chunk ID 和正文 |
| Generation | 使用原始问题和证据生成回答，提示资料不足时不要编造 |
| 索引持久化 | 通过文件元数据 Hash 与 manifest 判断是否复用或重建 FAISS 索引 |

加权 RRF：`score(d) = Σ weight_i / (k + rank_i(d))`，仅累加实际召回该文档的检索器排名贡献，避免直接比较不同检索器的原始分数。

### 4.2 智能报价：Tool Calling 与确定性计算

```text
报价需求 → LLM 选择工具并提取参数 → Pricing Tool
        → 规则价格计算 + 历史案例匹配 → ToolMessage → LLM 组织结果
```

通过 Pydantic 定义水质参数 Schema，使用 `bind_tools()` 实现工具调用，手动处理 `tool_calls`、工具参数、`ToolMessage` 及模型二次调用。

**制度参考价计算（V1.0 实现）**

```text
ratio_i = 实测水质_i / 计价限值_i
max_ratio = max(ratio_i)
rule_price = base_cost × max(max_ratio, 1.2)
```

历史案例采用按各指标限值归一化的绝对差值，计算有效匹配指标的平均距离，并按距离排序取前三条。同时返回 `matched_count` 和 `coverage`，用于辅助判断历史案例的可比性。缺失值转换为 `None`，结果转换为字典列表以便 JSON 传递。

当前代码中的基础成本为 10.0 元/吨（测试配置）；正式业务参数须经确认。参考价与历史成交价均不代表最终商务报价。

### 4.3 智能合同：结构化输出与人机协同

```text
自然语言 → ContractDraft 结构化提取 → draft_data
        → 用户补充/修改 → confirmed → 后端合并与校验
        → 人工确认 → 生成前再次校验 → Word 初稿 → 下载
```

- 使用 `with_structured_output()` 提取合同字段，未提供的信息不主动补全。
- 用户修改后的参数优先于初始提取值；校验 25 项必填字段、单价、税率、付款期限、日期及部分数值型水质指标。
- 通过 `need_info`、`invalid_input`、`confirmation_required`、`generated` 等状态协调前后端。
- 采用 python-docx 填充罐车合同模板，支持跨 Word run 替换占位符，尽量保留原格式。
- `generate` 阶段复用后端校验函数，直接调用接口也不能跳过已实现的校验规则。人工确认目前由前端流程管理，尚未实现服务端审批状态。

## 5. 技术栈

| 层级 | 技术 |
| --- | --- |
| 语言与数据处理 | Python、Pandas、Pydantic |
| AI 应用 | LangChain、DeepSeek、Tool Calling、Structured Output |
| 检索 | jieba、rank-bm25、BAAI/bge-m3、FAISS、Weighted RRF |
| Web 应用 | FastAPI、Uvicorn、Streamlit、Requests |
| 文档处理 | python-docx、OpenPyXL |
| 实验与测试 | Jupyter Notebook、Pytest、Swagger/OpenAPI |
| 版本管理 | Git、GitHub |

## 6. 项目目录（核心部分）

```text
industrial-wastewater-ai/
├── app.py                         # Streamlit 前端
├── api.py                         # FastAPI 接口、资源初始化、Handler
├── main.py                        # RAG 初始化与调用入口
├── evaluate.py                    # 检索评估脚本
├── docs/ingestion.md              # 入库操作说明
├── config/ingestion.example.toml  # 入库配置示例
├── requirements-ingestion.txt     # 入库解析依赖
├── tutorials/ingestion/           # 14课教程、练习、测试与毕业项目
├── src/
│   ├── ingest/                    # 离线文档入库与快照发布
│   ├── buesiness_router.py         # 业务路由（沿用仓库文件名）
│   ├── loader.py                  # 知识文档加载
│   ├── retrieval.py               # BM25 / FAISS
│   ├── query_processing.py        # Query Rewrite
│   ├── fusion.py                  # Weighted RRF
│   ├── indexing.py                # 索引有效性与 manifest
│   ├── rag.py                     # RAG 流程编排
│   ├── evaluation.py              # 检索评价指标
│   ├── schemas.py                 # 报价工具 Schema
│   ├── agent.py                   # 报价 Tool Calling 流程
│   ├── tools.py                   # 报价工具封装
│   ├── pricing.py                 # 报价及历史案例计算
│   ├── contract_extract.py        # 合同结构化提取
│   ├── contract_flow.py           # 参数合并及校验
│   └── generate_tanker_contract.py # Word 模板生成
├── data/
│   ├── processed/                 # 预处理知识文档
│   ├── eval/                      # 检索评估数据
│   ├── construct/price_history.xlsx
│   └── faiss_index/               # 本地索引及 manifest
├── templates/                     # 合同模板
├── output/                        # 生成文件
├── notebooks/                     # 实验与分析
└── tests/                         # 部分模块测试
```

## 7. 本地运行

当前项目已在 macOS / Windows 的既有 Conda 环境中进行开发测试。仓库当前未提供完整锁定的依赖清单，以下命令适用于已有项目环境；全新环境需按实际 import 安装兼容依赖，后续将补充可复现环境配置。

在项目根目录创建 `.env`（不提交 Git）：

```dotenv
SILICONFLOW_API_KEY=your_api_key
HUOSHAN_API=your_api_key
```

`SILICONFLOW_API_KEY` 用于当前 RAG、Embedding 及主业务 LLM；`HUOSHAN_API` 用于 `lifespan` 中保留的合同审查模型初始化（该审查接口目前未开放）。确认授权的数据文件及合同模板已准备就绪。只加载可信来源的本地 FAISS 索引。

启动后端：

```bash
python -m uvicorn api:app --reload
```

另开终端，在相同项目目录及环境中启动前端：

```bash
streamlit run app.py
```

- 前端：http://127.0.0.1:8501
- Swagger：http://127.0.0.1:8000/docs

统一业务入口示例：

```bash
curl -X POST http://127.0.0.1:8000/agent \
  -H 'Content-Type: application/json' \
  -d '{"business_type":"rag","payload":{"question":"外委污水接收前需要哪些评估？"}}'
```

`business_type` 支持 `rag`、`pricing`、`contract`；合同 `payload.action` 支持 `extract`、`check`、`generate`。原 `/ask`、`/price` 接口保留，合同文件通过 `GET /download/{file_name}` 获取。

### 本分支：离线入库与教程运行

Python 3.11 或 3.12，在仓库根目录执行：

```bash
python -m tutorials.ingestion.examples.lesson_01
python -m unittest discover -s tutorials/ingestion/tests -v
```

基础课与毕业项目的纯文本路线使用标准库；四格式解析与可选检索示例需要对应依赖。独立练习未完成时会报 NotImplementedError，属于预期行为。完整学习入口见 [教程 README](tutorials/ingestion/README.md)。

正式入库：先复制 `config/ingestion.example.toml` 为 `config/ingestion.local.toml`，配置授权原件及独立输出目录，再执行：

```bash
python -m pip install -r requirements-ingestion.txt
python -m src.ingest plan --config config/ingestion.local.toml
python -m src.ingest run --config config/ingestion.local.toml
```

详细配置及发布、撤回、重跑、历史快照说明见 [docs/ingestion.md](docs/ingestion.md)。默认沿用旧语料；设置 `RAG_INGEST_ROOT` 可加载新快照。外部 Embedding 和 LLM 调用须满足全局 `RAG_ALLOW_EXTERNAL_API=1` 与逐文档 `external_api_approved = true` 授权。可设置 `RAG_PARENT_CONTEXT=1` 扩展父块。切换快照后重启 API worker；失效或落后的语料会触发服务保护。不要将真实原件、缓存、快照或生成合同提交到公开仓库。

```bash
python -m pytest tests/ingestion
```

以上为可复现验证入口，本次 README 更新未重新执行测试。第 14 课的本地测试向量仅用于接口教学，不代表 BGE-M3 的业务检索质量。

## 8. 评估与测试

### RAG 检索评估

已有小规模人工标注数据集，区分正式问法与口语问法，使用 Hit@3 和 MRR@3 比较检索方案。历史实验固定 rewritten query，减少改写波动影响。

| 历史实验方案 | Hit@3 | MRR@3 |
| --- | ---: | ---: |
| Query Rewrite + FAISS | 70% | 58.33% |
| Query Rewrite + BM25 + FAISS + RRF | 70% | 65.00% |

以上为原 README 记录的小样本历史结果，并非本次重新运行获得的成绩；评估脚本与线上召回参数存在差异，不能视为当前系统完整性能指标。

```bash
python evaluate.py
```

### V1.0 本地人工回归

| 模块 | 已验证场景与结果 |
| --- | --- |
| RAG | 精确指标查询、业务流程综合、口语问答、超标判断、资料不足与域外问题；宽泛接收标准问题存在证据遗漏 |
| 报价 | 计价指标、最低倍率、超标计算、历史案例匹配、负值拦截等样例；LLM 数值提取稳定性仍需验证 |
| 合同 | 正常生成及下载、缺失字段、非法数值与日期、返回修改、直接调用生成接口的二次校验 |

现有 Pytest 覆盖部分文档加载、融合、评估及索引模块；部分旧测试与最新接口尚需同步，未宣称全量自动化测试通过。

## 9. 当前局限与下一阶段计划

V1.0 已完成三个业务模块的本地闭环，但仍处于原型验证阶段，尚无正式生产部署或实际效率提升统计。当前知识库规模有限，报价参数及合同模板仍需业务复核；合同 pH 范围校验、固定输出文件名导致的并发问题、服务端权限及审批状态、日志和数据安全治理尚待完善。

**下一阶段重点：RAG 深度工程化（V1.1）**

- 在独立开发分支已有 Document Ingestion Pipeline 实现的基础上，完成学习、测试、真实授权语料验证及合并验收。
- 扩充经授权的知识资料，建立更充分的评估集，保留原文证据位置以支持不同切片策略对比。
- 对照实验：BM25、向量检索、混合检索、Rerank、父子文档、Metadata Filtering、Query Rewrite。
- 完善 Recall@K、Precision@K、MRR、引用准确性、延迟和成本评估，以实验结果驱动技术选型。
- 企业部署、SQL 数据查询与 LangGraph 多工具编排作为后续阶段，按实际业务需求推进。

## 10. 数据与使用边界

原始企业资料、API Key、真实客户信息及生成合同应按授权范围管理。公开仓库仅应使用可公开或充分脱敏的数据；本地运行不等于模型推理完全在本地，外部模型 API 调用须符合公司数据安全要求。

本项目用于 AI 工程实践及业务辅助探索，不构成正式污水接收许可、商务报价或可直接签署的合同。
