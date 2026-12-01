# 工业污水 AI 项目全面技术审查与未来发展规划

> **审查对象**：`industrial-wastewater-ai`（工业污水处理 AI 业务助手）
> **审查日期**：2026-11-27
> **审查基准**：Git 提交 `4fea06b`（main 分支，含未提交改动）
> **代码规模**：1646 行 Python（含测试与脚本）/ 20 个测试函数 / 36 条 chunk / 26 次提交（2026-09-21 → 2026-11-18）
> **审查方式**：全量读取源码、测试、数据、Notebook、Git 历史；本地实际执行测试套件与关键路径；不对项目做任何修改

---

## 目录

1. [项目现状总结](#一项目现状总结)
2. [当前架构图](#二当前架构图)
3. [技术质量评价](#三技术质量评价)
4. [主要问题及风险](#四主要问题及风险)
5. [功能发展方向](#五功能发展方向)
6. [未来三个月开发路线](#六未来三个月开发路线)
7. [个人学习路线](#七个人学习路线)
8. [职业竞争力评价](#八职业竞争力评价)
9. [下一步最值得执行的五件事](#九下一步最值得执行的五件事)
10. [技术负责人视角：接下来一个月](#十技术负责人视角接下来一个月)
11. [附录：审查方法与证据清单](#十一附录审查方法与证据清单)

---

## 核心结论（先读这一节）

**这是一个"技术验证做得扎实、工程化几乎为零"的学习型项目。**

### 三个真实的优点

1. **RRF、Hit@k、MRR 全部手写，不是调库。** 说明理解算法本身，而非只会拼装 LangChain。
2. **做了公平对比的实验设计。** 把 `rewritten_query` 固定在评估数据集里（`data/eval/retrieval_eval_colloquial.json`），避免 LLM 改写波动干扰不同检索策略的对比。这个意识在自学者中极罕见，是这份代码里最值钱的东西。
3. **写了 `docs/failure_cases.md`，并主动决定不引入 Reranker**，还给出了判断依据（先区分 Recall 问题还是 Ranking 问题）。这是产品思维，不是学生思维。

### 一个结构性缺陷

**广度优先，深度不足。**

三个模块（RAG / 报价 / 合同审查）并行铺开，但底下没有任何工程底座：无 `requirements.txt`、无 venv、无日志、无异常处理、无数据库、无鉴权、无 CI。

结果：**三个模块目前没有一个是"能交给别人跑起来"的。**

实测 `pytest tests/` 结果为 **6 失败 / 14 通过**，其中 1 个失败源自生产环境的真 bug（`src/rag.py:13`），2 个 bug 会让核心卖点在现场失效。

### 一句话定位

> 你目前处于 **"RAG 应用开发者（入门偏上）"** 阶段；
> 技术判断力明显高于技术水平；
> 最大的风险不是技术不够，而是"永远在学新东西，永远不做完一个"。

---

## 一、项目现状总结

### 1.1 规模与节奏（实测数据）

| 指标 | 实测值 | 备注 |
|---|---|---|
| Python 代码总量 | 1646 行 | 含测试、脚本、`.ipynb_checkpoints` 备份文件 |
| 源码模块 | 12 个（`src/*.py`） | `agent / contract_review / evaluation / fusion / indexing / loader / pricing / query_processing / rag / retrieval / schemas / tools` |
| Git 提交 | 26 次 | 2026-09-21 → 2026-11-18（约 8 周） |
| 跟踪文件 | 53 个 | 含 9 个 notebook、1 个 `FETCH_HEAD` |
| 仓库体积 | 708 KB | 正常 |
| 知识库 chunk | **36 条** | 去重后实际 35 条（`src/loader.py:19-26` 静默丢弃 1 条） |
| 检索评估集 | 20 题 | 正式 10 + 口语 10，**但只有 7 组不同答案，仅覆盖 5 个 chunk** |
| 合同审查规则 | 3 条 | 另有一份改进版 `contract_rules_win_rebuild.json` 未被启用 |
| 报价历史数据 | 7 行 / 8 行 | 两份 Excel，**列名互不兼容** |
| 测试函数 | 20 个 | **6 红 14 绿**（实测） |
| 依赖声明文件 | **0 个** | 无 `requirements.txt` / `pyproject.toml` |
| 数据库 | **0 个** | Excel 充当数据层 |
| 部署配置 | **0 个** | 无 Dockerfile / compose / 启动脚本 |

### 1.2 提交时间线

```
2026-09-21  ×1   初始搭建
2026-10-16  ×4   Windows 文档处理 notebook（148 cell）
2026-10-21  ×1   
2026-10-23  ×1   RAG pipeline + 检索评估
2026-10-26  ×1   BM25 + FAISS 评估测试
2026-10-27  ×1   ask API + lifespan
2026-10-28  ×5   Streamlit 前端 + 索引持久化 + 评估实验
2026-10-29  ×1   上下文与 loader 单测
2026-10-30  ×1   FAISS 索引校验
2026-11-01  ×1   Query Rewrite + 混合检索
2026-11-08  ×2   Agent tool-calling
2026-11-09  ×1   报价分析
2026-11-11  ×3   报价历史数据 + 报价工具 + 定价逻辑模块化
2026-11-12  ×1   README 大改
2026-11-13  ×1   报价接入 FastAPI/Streamlit
2026-11-14  ×1   合同规则 + docx 解析
2026-11-16  ×3   合同审查 notebook + Mac 周末备份 + 合并
2026-11-17  ×1   合同审查实现 + 报告生成
2026-11-18  ×2   合同审查接入 FastAPI/Streamlit
```

**这个节奏说明**：学习能力强、推进快，但每个功能从"开始"到"接入 API"平均只有 1-2 天 → **没有时间做工程收尾**。

### 1.3 模块依赖关系（实测 import 图）

```
app.py (Streamlit UI)
   │  HTTP 127.0.0.1:8000（硬编码 app.py:18, app.py:58）
   ▼
api.py (FastAPI)
   ├─ /ask              → main.get_rag_answer → src.rag.rag_answer
   ├─ /price            → src.agent.pricing_agent → src.tools.wastewater_price_tool → src.pricing
   └─ /contract-review  → src.contract_review.review_contract → export_contract_report
   │
   └─ lifespan (api.py:24-49)
        └─ main.initial_rag()
             ├─ src.loader.load_documents
             ├─ src.retrieval.build_bm25
             ├─ src.indexing.{collect_file_metadata, generate_metadata_hash, is_index_valid}
             └─ FAISS.load_local / src.retrieval.build_faiss

src/rag.py      → src.retrieval, src.fusion, src.query_processing
src/tools.py    → src.pricing, src.schemas
evaluate.py     → src.evaluation, src.fusion, src.loader, src.retrieval, src.query_processing
main.py         → src.loader, src.retrieval, src.fusion, src.rag, src.indexing
```

**关键问题**：`api.py:3` 写的是 `from main import initial_rag, get_rag_answer` —— **把顶层启动脚本当模块 import**。这是一个反模式：

- `main.py` 里的 50 行注释代码（55-104 行）会跟着被加载
- `main.py` 的 `if __name__ == "__main__"` 块与模块职责混淆
- 无法独立测试 `initial_rag`
- 后续若要用 `uvicorn api:app --reload`，任何对 `main.py` 的编辑都会触发整链重载

正确做法：`initial_rag()` 移到 `src/bootstrap.py`（或 `src/rag.py`），`get_rag_answer()` 是纯 wrapper（`main.py:44-46` 只有 2 行 body），应直接删除，调用处改调 `rag_answer`。

### 1.4 已完成 / 部分完成 / 未完成（逐模块判定）

| 模块 | 状态 | 判定依据 |
|---|---|---|
| 文档加载 | ✅ 完成 | `src/loader.py:6-26`，2 个测试通过 |
| BM25 检索 | ✅ 完成 | `src/retrieval.py:5-25`，未去停用词 |
| FAISS 检索 | ✅ 完成 | `src/retrieval.py:38-55` |
| RRF 融合 | ✅ 完成 | `src/fusion.py:1-19`，但存在不对称权重 |
| Query Rewrite | ⚠️ 部分 | `src/query_processing.py:6-18`，无重试 / 无降级 / 无缓存；`failure_cases.md` 自述其会反向伤害检索 |
| 检索评估 | ⚠️ 部分 | 仅 Hit@k / MRR；**无 Hit@5**；BM25 用 `question`、FAISS 用 `rewritten_query`，口径不一致 |
| 生成质量评估 | ❌ 未做 | 无忠实度、无引用准确率、无人工标注答案 |
| 索引持久化 | ✅ 完成 | 实测 hash 有效（`b156f30c…`）；但 hash 只含文件名+大小+mtime |
| FastAPI | ⚠️ 部分 | 3 个接口能跑；无鉴权、无 `/health`、无 `response_model`、无超时、全同步 |
| Streamlit | ⚠️ 部分 | 3 个功能可用；URL 硬编码、`report_data` 作用域脆弱、无会话历史 |
| 报价工具 | ⚠️ 部分 | 规则计算可用（5 个测试通过）；**历史匹配在生产路径上恒为空** |
| 报价 Agent | ⚠️ 部分 | 只处理第一个 `tool_call`（`src/agent.py:37-40`）；无循环、无错误恢复、无追问 |
| 合同审查 | ⚠️ 部分 | 能出 Word 报告；**一条规则失败致整体崩溃**；规则库仅 3 条 |
| 数据持久化 | ❌ 未做 | 零数据库 |
| 部署 | ❌ 未做 | 无 Dockerfile / requirements / .env.example |
| 认证与安全 | ❌ 未做 | 3 个接口全部裸奔；上传无大小限制 |
| CI/CD | ❌ 未做 | 无 `.github/` |

### 1.5 当前项目在做什么（一段话说清）

系统把 4 份企业文档（`f002` 管理实施细则、`f010` 业务手册、`f018`/`f021` 两份水质分析表）切成 35 个 chunk，用 `bge-m3` 做向量化 + `jieba`+BM25 做关键词检索，融合后取 Top-5 拼 context，交给 DeepSeek 生成带 `chunk_id` 引用的回答；另有一个报价工具（按多指标相对接收标准的倍数取最大值 × 基数）和一个合同审查工具（3 条规则逐条过 LLM，输出三态结构化结果 + Word 报告）。

**能用，但每一环都有"看起来对、实际不对"的地方。**

---

## 二、当前架构图

```mermaid
flowchart TB
    subgraph UI["前端 app.py (Streamlit)"]
        U1["知识库问答"]
        U2["智能报价"]
        U3["合同审查"]
    end

    subgraph API["后端 api.py (FastAPI)"]
        A1["POST /ask<br/>同步"]
        A2["POST /price<br/>同步"]
        A3["POST /contract-review<br/>同步·文件上传"]
        LS["lifespan 启动初始化<br/>api.py:24-49"]
    end

    subgraph RAG["RAG 链路 src/"]
        R1["query_processing<br/>rewrite_query"]
        R2["retrieval<br/>bm25_search k=10"]
        R3["retrieval<br/>faiss_search k=5"]
        R4["fusion<br/>rrf_fusion k=60<br/>w=0.5/1.0"]
        R5["rag<br/>build_context top_k=5"]
        R6["rag<br/>generate_answer"]
    end

    subgraph AGT["报价链路 src/"]
        G1["agent<br/>pricing_agent<br/>单轮·单工具"]
        G2["tools<br/>wastewater_price_tool"]
        G3["pricing<br/>analyze_wastewater_price<br/>规则价 + 历史Top3"]
    end

    subgraph CT["合同链路 src/"]
        C1["contract_review<br/>load_contract_docx"]
        C2["contract_review<br/>review_contract<br/>for rule in rules"]
        C3["contract_review<br/>export_contract_report"]
    end

    subgraph DATA["数据层（无数据库）"]
        D1[("data/processed<br/>4 JSON · 36 chunks")]
        D2[("data/faiss_index<br/>faiss + pkl + manifest")]
        D3[("data/rules<br/>2 份规则 JSON")]
        D4[("price_history.xlsx<br/>2 份 · schema 冲突")]
    end

    EXT["硅基流动 API<br/>DeepSeek-V3.2 / V4.1<br/>bge-m3 Embedding"]

    U1 --> A1
    U2 --> A2
    U3 --> A3

    LS --> D1
    LS --> D2
    LS --> D4

    A1 --> R1
    R1 --> R2
    R1 --> R3
    R2 --> R4
    R3 --> R4
    R4 --> R5
    R5 --> R6

    A2 --> G1
    G1 --> G2
    G2 --> G3

    A3 --> C1
    C1 --> C2
    C2 --> C3

    R2 -.读取.-> D1
    R3 -.读取.-> D2
    G3 -.读取.-> D4
    C2 -.读取.-> D3

    R1 -.调用.-> EXT
    R6 -.调用.-> EXT
    G1 -.调用.-> EXT
    C2 -.调用.-> EXT
    LS -.bge-m3.-> EXT

    classDef broken fill:#ffe6e6,stroke:#d33,stroke-width:2px,color:#a00
    classDef ext fill:#fff4e6,stroke:#e80,stroke-width:1.5px,color:#a50
    class D4 broken
    class EXT ext
```

### 图中两个必须注意的点

**① `D4` 标红 —— 报价数据源有两份且互不兼容**

| 文件 | 水质列名 | 价格列名 | 行数 |
|---|---|---|---|
| `data/construct/price_history.xlsx` | `COD_mg_L`、`NH4_N_mg_L`、`TP_mg_L` | `initial_quote_yuan_per_t`、`agreed_price_yuan_per_t`、`actual_settlement_price_yuan_per_t` | 8 |
| `data/structured/price_history.xlsx` | `COD`、`NH3_N`、`TP` | `initial_quote`、`actual_settlement_price`、`contract_price` | 7 |

`src/pricing.py:25` 的筛选条件是：

```python
features = [feature for feature in water_quality if feature in history_df.columns and feature in limits]
```

只认 `COD_mg_L` 这种命名。**用 `structured` 版跑，历史匹配静默返回 `[]`，不报错、不警告。** 实测确认：

```
输入: {'COD_mg_L': 8000, 'NH4_N_mg_L': 500}, limits={'COD_mg_L':600,'NH4_N_mg_L':30}, base_cost=8.93
输出: historical_cases: []
```

**② 橙色 `EXT` —— 全链路依赖外部 API**

Embedding、Query Rewrite、答案生成、合同审查，全部走 `api.siliconflow.cn`。这是后续售前最大的一票否决风险，见 §4.3。

---

## 三、技术质量评价

### 3.1 代码规范 —— 不及格（但可修）

| 问题 | 位置 | 说明 |
|---|---|---|
| 拼写错误进变量名 | `main.py:44` `get_rag_answer(query,bm25,vectore,documnts,llm)` | `vectore`、`documnts` 贯穿 `api.py:57,66` |
| 拼写错误进函数内变量 | `src/retrieval.py:27` `retireval_doc` | 函数名 `build_retrieval_documents` 但变量是 `retireval` |
| 拼写错误进形参 | `src/indexing.py:23` `save_manifest(index_path, matahash)` | |
| 拼写错误进伪代码 | `notebooks/document_processing_win.ipynb` `def load_document(slef, datapath)` | |
| 死代码 50 行 | `main.py:55-104` | 整块注释，应用 git 历史保管 |
| 死代码 38 行 | `evaluate.py:52-89` | `faiss_evaluate` 整块被注释，替代品改名为 `new_faiss_evaluate` |
| 死代码 16 行 | `evaluate.py:212-227` | 主流程的多组注释调用 |
| 不可达代码 | `src/agent.py:49` `raise NotImplementedError("Agent流程尚未实现")` | 在 `return` 之后 |
| 不可达分支 | `src/contract_review.py:81-86` | `with_structured_output` 默认不返回含 `parsed` 的 dict，此分支永不执行 |
| 根目录脚本污染 | `test_pricing.py`（0 断言、导入即读 Excel）、`main_test_pricing.py` | `test_pricing.py` 命中 pytest 收集规则，CI 中必报错 |
| 空测试文件 | `tests/test_basic.py`（0 字节） | `.pytest_cache` 里还留有 `test_add` 记录 |
| 缺失包标识 | 无 `src/__init__.py` | 靠隐式命名空间包侥幸运行，打包 / mypy / 部分测试收集器会失败 |
| 无 docstring | 全项目仅 2 处（`src/tools.py:7-12`、`src/agent.py:9-17`） | |
| 拼写错误进用户可见文本 | `src/contract_review.py:133` `doc.add_paragraph(f'建议建议为：{result.suggestion}')` | 出现在交付给客户的 Word 报告里 |

**判断**：这不是风格问题，是**可维护性问题**。任何接手者看到 `documnts`、`matahash`、`retireval_doc`、`建议建议为`，都会先怀疑仓库是否有人维护。售前技术尽调时这是减分项。

### 3.2 模块化程度 —— 及格，这是强项

**做得对的：**
- `loader / retrieval / fusion / indexing / rag` 职责切得干净
- `rag.py` 作为编排层，底层模块各自负责实现，分层正确
- `indexing.py` 的 hash 校验逻辑（`collect → hash → manifest → is_index_valid`）是标准做法，且有 3 个测试

**做得不对的：**
- **分层倒挂**：`api.py:3` `from main import ...`，把顶层脚本当库用
- **类型标注骗人**：`src/tools.py:4` `def create_pricing_tool(...) -> dict:`，实际返回 `StructuredTool`
- **副作用式初始化**：`src/query_processing.py:4` 模块导入即执行 `load_dotenv()`；`api.py` 在 lifespan 里又 load 一次。测试时无法隔离
- **未使用变量**：`src/query_processing.py:5` `api_key` 定义后从未使用
- **全项目 0 个 class**：`create_pricing_tool`（`src/tools.py:4-14`）用闭包捕获 `history_df/limits/base_cost`。一旦要加缓存、加配置、加多实例，必须重构
- **模型定义位置混乱**：`ContractReviewResult` 定义在 `src/contract_review.py:10`，而 `src/schemas.py` 存在却没放进去

### 3.3 异常处理 —— 基本为零

全项目 `try/except` 只出现在 `app.py:15,44,66,75`，且只捕获 `requests.exceptions.RequestException`。**业务代码（`src/*.py`）0 处异常处理。**

按调用顺序列出后果链：

| # | 触发点 | 位置 | 后果 |
|---|---|---|---|
| 1 | Query Rewrite 的 LLM 超时 | `src/query_processing.py:17` | 未捕获 → FastAPI 500 + 堆栈泄露 |
| 2 | 硅基流动限流（429） | 同上 | 500，用户只看到 "Internal Server Error" |
| 3 | 报价工具参数非法 | `src/pricing.py:9,11` 主动 `raise ValueError` | 在 Agent 中被包装成 `ToolException` → 未捕获 → 500 |
| 4 | 合同结构化解析失败 | `src/contract_review.py:83` | `raise ValueError` → **3 条规则里 1 条失败，整份作废** |
| 5 | 规则编号不符 | `src/contract_review.py:88` | 同上 |
| 6 | FAISS 索引损坏 | `main.py:30` | 应用启动直接失败，无"重建索引"兜底 |
| 7 | docx 解析异常 | `api.py:81` | 未捕获 → 500 |

**这是当前最影响稳定性的单一问题**：外部 LLM 的可用性不可控，但项目没做任何隔离，等于把外部抖动 100% 传导给用户。

### 3.4 日志 —— 没有

全项目有效 `print()` 共 6 处（`api.py:48`、`main.py:29,32,42`、`evaluate.py` 若干）。`import logging` 出现 **0 次**。

**没有记录任何**：用户问了什么、改写成了什么、召回了哪些 chunk、score 多少、耗时多少、token 花了多少。

**这意味着无法回答任何运营问题**：
- 哪个问题最常被问？
- 哪类问题答得差？
- 一次问答成本多少？
- 慢在哪一步？

`README.md` 第 24 节自己写了 "Observability: 记录 Original Query / Rewritten Query / Retrieved Documents / Retrieval Scores / Latency / Token Usage" —— **这一节目前是 0 实现**。

### 3.5 配置管理 —— 不及格

**依赖声明：无。**

实测两个解释器都无法跑起项目：

| 解释器 | 已装 | 缺失 |
|---|---|---|
| `~/.workbuddy/binaries/python/3.13.12` | `et_xmlfile`、`openpyxl`、`pip` | 几乎全部 |
| `…/Programs/Python/Python313` | `pandas`、`langchain_*`、`fastapi`、`streamlit`、`langgraph`、`chromadb` | `jieba`、`rank_bm25`、`pytest` |

为运行测试，本次审查额外安装了 `pytest`、`jieba`、`rank_bm25`（仅本地验证，未改动项目依赖）。

**硬编码清单：**

| 配置项 | 位置 | 问题 |
|---|---|---|
| `model="BAAI/bge-m3"` | `main.py:21` | Embedding 模型硬编码 |
| `model="deepseek-ai/DeepSeek-V4.1-Flash"` | `main.py:38` | RAG 用 V4.1 |
| `model="deepseek-ai/DeepSeek-V3.2"` | `api.py:36` | **合同审查用 V3.2，与 RAG 不同模型** |
| `base_url="https://api.siliconflow.cn/v1"` | `main.py:22,39`；`api.py:35`；`evaluate.py:183,195` | 5 处重复 |
| `base_cost=10.0` | `api.py:46` | **测试用 8.93** |
| `limits={COD:600, NH4_N:30, TP:3.2}` | `api.py:28-32` | 应来自制度配置 |
| 规则路径 | `api.py:82` | `data/rules/contract_rules.json` 硬编码 |
| API 地址 | `app.py:18,58` | `127.0.0.1:8000` 硬编码 |
| `k=5 / k=10 / k=60 / top_k=5 / weights 0.5:1.0` | `src/rag.py:39-42`、`src/fusion.py:1` | 全部魔法数字 |

**其他配置问题：**
- `configs/` 目录为空（2026-09-21 创建，从未使用）
- 无 `.env.example`（`.gitignore:4` 写了 `!.env.example` 但文件不存在）
- `base_cost=10.0` vs 测试 `8.93` 是最严重的一致性问题：**单测验证的是 8.93 的算法，线上跑的是 10.0 的基数 → 测过了不代表线上对**

### 3.6 RAG 质量 —— 分环节评价

#### 3.6.1 文档解析：未纳入代码库（最大问题）

`data/processed/*.json` 是**成品数据**，生成它们的逻辑散落在 `notebooks/document_processing_win.ipynb`（148 个 code cell）里。

后果：
- 新增一份制度文件，**无法通过命令重新入库**
- 分块参数、清洗规则、metadata 生成规则全在 notebook 里，**不可复现、不可 review、不可测**
- 该 notebook 内还混有一个做菜 RAG 练习（`dish_name`、`CATEGORY_MAPPING`、`红烧鱼.md`、`difficulty` 字段）。作为学习记录合理，但放在交付仓库里，技术尽调时会被质疑代码来源

#### 3.6.2 分块：35 个 chunk，质量不均

实测长度分布：

```
chunks = 36   min = 38   max = 1142   mean = 306.0   median = 161.5
```

- **最短 38 字符**：语义不完整，检索时是噪声
- **最长 1142 字符**：`F021_C001`，整张水质对比表塞进一个 chunk，内容是
  `项目:PH|燕山威立雅:√|指标（工艺卡片）-NKY:6.5-8.5|指标（工艺卡片）-XQ:6.5-9.5|...`
  **表格没有转成可语义检索的形式**
- **机械拼接**：`F018_C001` 是 `指标：COD（mg/L）车间原进水：300.74…，丰泰水质：1083…` 的重复句式堆叠，未自然语言化

#### 3.6.3 Metadata：4 套 schema、无统一契约

实测每个文件的 metadata 键集合：

| 来源 | 键集合 | 缺失 |
|---|---|---|
| `f002_documents.json`（17 chunk） | `file_id, source_file, doc_type, scope, plant, case_id, section, subsection, chunk_id, content_type`（部分含 `table_id`） | — |
| `f010_documents.json`（16 chunk） | 同上但**无 `content_type`** | `content_type` |
| `f018_documents.json`（2 chunk） | `file_id, chunk_id, case_id, section, source_file` | `doc_type, scope, plant` |
| `f021_documents.json`（1 chunk） | `file_id, chunk_id, section, source_file` | **连 `case_id` 都没有** |

**关键发现**：全项目 metadata 键总集为

```
['case_id','chunk_id','content_type','doc_type','file_id','plant','scope','section','source_file','subsection','table_id']
```

**没有 `source` 键**。而 `src/rag.py:13` 取的是 `doc.metadata.get('source','未知来源')` —— 这就是 P0-1 的根因。

#### 3.6.4 检索：方案对，参数可疑

| 问题 | 位置 | 说明 |
|---|---|---|
| **不对称权重无依据** | `src/fusion.py:1` `bm25_weight=0.5, faiss_weight=1.0` | FAISS 权重是 BM25 的两倍；代码、注释、README 均未解释原因。README 第 5 节还写着 `RRF Score ≈ 1/(k+rank)`（等权版），**文档与代码不一致** |
| **jieba 未去停用词** | `src/retrieval.py:6,10` | `的`、`了`、`是` 全部进 BM25 倒排；短查询会被高频虚词稀释 |
| **召回上限被压制** | `src/rag.py:39-42` | FAISS 取 k=5，BM25 取 k=10，融合后取 10，最后 `build_context(top_k=5)`。**向量检索只给 5 条，却要和 BM25 的 10 条在 RRF 中竞争** |
| **未接上的优化** | `src/retrieval.py:26-37` `build_retrieval_documents` | 把 `section/subsection` 拼进检索文本 —— **定义了但从未被调用**。这是高性价比的未完成实验 |
| **chunk 静默丢失** | `src/loader.py:19-26` | 实测 `F002_C016` 出现 2 次（内容完全相同），去重后 36 → 35。丢失无日志、无警告 |
| **索引 hash 不可移植** | `src/indexing.py:12-16` | hash 只包含 `file_name + file_size + mtime`。换机器 checkout 后 mtime 变化 → 必然误判重建 → 白烧 embedding 费用 |

#### 3.6.5 重排：未做（决定方向正确，但证据链缺一环）

`README.md` 第 21 节的论证方向是对的：

> 先通过 Evaluation 判断：问题来自 Recall 还是 Ranking？

**但证据链缺关键一环：没有算 Hit@5。**

- 若 Hit@5 ≈ Hit@3 → 是 Recall 问题，加 Reranker 无用，应改 chunk 或改写
- 若 Hit@5 >> Hit@3 → 是 Ranking 问题，Reranker 有效

`evaluate.py:143` 已经 `rrf_fusion(..., top_k=5)`，**原始数据已具备，只是没算 Hit@5**。补一个 `hit_at_k(k=5)` 调用即可定论 —— 投入 15 分钟，消除一个悬而未决的决策。

#### 3.6.6 生成：最大缺口是"没有验证"

`src/rag.py:20-36` 的 prompt 要求"引用 chunk_id"，但：

1. **没有验证 LLM 引用的 chunk_id 是否真实存在于 context 中。** 模型可以编造 `F010_C099`，系统无从发现。
2. **`api.py:59-62` 只返回 `{question, answer}`，不返回 sources 结构。** README 宣称的"可追溯"在 API 层面**没有交付** —— 追溯信息只存在于 LLM 的自由文本中。
3. 无上下文 token 预算控制（当前 chunk 小，不痛；语料一扩就炸）。
4. 无多轮：`generate_answer(query, context, llm)` 无 history 参数。

**这是最该马上修的"低成本、高象征意义"的一条**：从 context 抽出 chunk_id 白名单，对 LLM 输出做引用校验，不匹配即标注。约 20 行代码，但把"可追溯"从**口号**变成**机制**。

### 3.7 FastAPI 工程实现 —— 能跑，不具备上线条件

| 检查项 | 状态 | 证据 / 说明 |
|---|---|---|
| 启动初始化 | ✅ | `api.py:24-49` 正确使用 `lifespan` |
| 资源复用 | ✅ | 存入 `app.state`（`api.py:27,39,45`） |
| 请求校验 | ✅ | `QuestionRequest`（`api.py:53-54`） |
| **响应模型** | ❌ | 三个接口均返回裸 `dict`（`api.py:59,69,93`），无 `response_model`，OpenAPI 中无 schema |
| **鉴权** | ❌ | 无 `Depends`、无 APIKey、无 JWT |
| **CORS** | ❌ | 未配置（当前依赖 Streamlit 服务端转发才未踩坑） |
| **健康检查** | ❌ | 无 `/health`、无 `/ready`，无法接负载均衡/k8s 探针 |
| **超时控制** | ❌ | LLM 调用无 timeout，请求可能挂数分钟 |
| **并发模型** | ⚠️ | 三个接口均为同步 `def` + 阻塞 LLM 调用，FastAPI 会丢进线程池；并发升高即打满 |
| **上传限制** | ❌ | `api.py:81` 直接把 `file.file` 交给 python-docx，大文件可打爆内存 |
| **错误码规范** | ❌ | 仅 1 处 400（`api.py:77`），其余全是 500 |
| **限流 / 幂等** | ❌ | 报价与审查可被重复调用，无限烧钱 |
| **大文件传输反模式** | ❌ | `api.py:92,100` 把生成 docx 的 base64 塞进 JSON。`data/reports/合同审查报告.docx` 实测 37788 字节，base64 后约 50KB。应改为 `report_id` + 独立下载接口，或直接 `FileResponse` |

### 3.8 Streamlit 实现 —— 原型水平

| 问题 | 位置 | 说明 |
|---|---|---|
| URL 硬编码 | `app.py:18,58` | `127.0.0.1:8000`，无法部署到非本机 |
| 潜在 NameError | `app.py:37-43` | `report_data` 在 `for` 循环内赋值（第 37 行，缩进 20），`st.download_button` 在循环外（第 38-43 行，缩进 16）。**若 `data["results"]` 为空列表，`report_data` 未定义 → NameError**。当前 3 条规则恒定非空，掩盖了问题 |
| 超时等于无保护 | `app.py:25` | `timeout=600` 秒 |
| 无进度反馈 | `app.py:16` | 合同审查需 3 次 LLM 调用（可能 30-60 秒），仅一个 spinner |
| 无错误分类 | `app.py:44-45,75-76` | 网络错 / 400 / 500 统一显示为"请求失败" |
| 无会话历史 | 全局 | 每次交互全页重跑，无法多轮 |
| 无对话式交互 | 全局 | `st.text_input` + 按钮，非 chat 界面 |

**判断**：Streamlit 做 demo 极快，但**不能做产品**（无路由、无状态管理、每次交互重跑整个脚本）。当前阶段保留是合理的（demo 优先），但必须知道它的天花板。

### 3.9 Pydantic 与结构化输出 —— 有意识，深度不足

**做得对的：**

1. `src/contract_review.py:14-15` 用 `Literal["符合要求","存在问题","无法判断"]` 约束枚举 ✅
2. `src/contract_review.py:39-41` 用 `with_structured_output(ContractReviewResult)` ✅
3. `src/schemas.py:3-12` 用 `Field(description=...)` 把领域知识编码进 schema：
   ```
   "COD、化学需氧量 → COD_mg_L；氨氮、NH4-N → NH4_N_mg_L"
   ```
   ✅ **这个设计很聪明**，把指标名映射交给 LLM，比写后处理规则更灵活
4. 三态设计中的 `"无法判断"` 是专业选择 —— 避免模型硬编造结论

**不足：**

| 问题 | 位置 | 说明 |
|---|---|---|
| 自由 dict 无 key 白名单 | `src/schemas.py:3` `water_quality: dict[str,float]` | LLM 可传 `{"COD": 8000}`（缺 `_mg_L`），`src/pricing.py:12` 会把它归入 `unpriced_indicators` → **静默变成"无法计价"而非报错**。用户看到空报价，不知原因 |
| 无长度约束 | `ContractReviewResult.evidence: str` | 模型理论可返回 500 字"原文" |
| 无 `extra="forbid"` | 所有 model | 多返回字段不报错 |
| 不可达分支 | `src/contract_review.py:81-86` | 历史遗留 |
| 结构化输出无重试 | `src/contract_review.py:80` | DeepSeek 结构化输出偶发失败是常态，一次失败 = 整份合同作废 |
| 模型定义分散 | `ContractReviewResult` 在 `contract_review.py`，`PricingInput` 在 `schemas.py` | 应统一到 `schemas.py` |

### 3.10 数据持久化 —— 完全空白

**零数据库。** 后果链：

| 需要存的东西 | 现在在哪 | 问题 |
|---|---|---|
| 报价历史 | `data/construct/price_history.xlsx` | 两份文件 schema 冲突、无法查询、无版本 |
| 客户水质档案 | 混在报价表的一行里 | 一个客户多次送样无法关联，无趋势 |
| 合同审查记录 | **不存** | 无法比对改版前后、无法审计、无法回溯 |
| 对话日志 | **不存** | 无法挖 badcase、无法扩评估集 |
| 用户反馈 | **不存** | 评估集只能手工造，永远长不大 |
| 制度文件版本 | JSON 文件 | 无法回答"这条制度何时失效"（`docs/agent_v02_design.md` §2.3 明确提了这个需求，但代码零实现） |

**这是"学习项目"与"产品"之间的分水岭。** 没有数据沉淀，系统永远不会变好。

### 3.11 测试 —— 数字难看，且原因是真 bug

**实测结果**（补装 `pytest`/`jieba`/`rank_bm25` 后）：

```
6 failed, 14 passed, 2 warnings in 25.07s
```

**逐条定性：**

| 失败测试 | 实际断言 | 根因 | 性质 |
|---|---|---|---|
| `test_context_top_k` | `assert '来源：A' in '来源：未知来源\|A\n内容：...'` | `src/rag.py:13` 取 `metadata['source']`，实际键是 `source_file` | 🔴 **生产 bug**（P0-1） |
| `test_context_join` | 同上 | 同上 | 🔴 **生产 bug**（P0-1） |
| `test_evaluate_bm25` | `KeyError: 'id'` | 测试数据缺 `id` 字段（`evaluate.py:23` 已改用它） | 🟡 测试过时 |
| `test_evaluate_faiss` | `AttributeError: faiss_evaluate` | 函数被改名 `new_faiss_evaluate`，旧版整块注释 | 🟡 测试过时 |
| `test_rrf_single_retriever` | `assert 0.008196… != 1/61` | RRF 从等权改为 0.5/1.0 加权 | 🟡 测试过时 |
| `test_rrf_two_retrievers` | `assert 0.024457… != 0.024325…` | 同上；且测试注释写着"下面的 assert 由你自己写" | 🟡 测试过时 |

**结论：6 红中 1 个是真 bug，5 个是测试没跟上代码。**

**更重要的：测试覆盖的真实缺口（比红绿更关键）**

| 模块 | 被测试文件引用次数 | 说明 |
|---|---|---|
| `src/agent.py` | **0** | Agent 完全没测 |
| `src/contract_review.py` | **0** | 合同审查完全没测 |
| `src/query_processing.py` | **0** | Query Rewrite 完全没测 |
| `src/tools.py` | **0** | 工具封装没测 |
| `src/schemas.py` | **0** | |
| `src/pricing.py` | 1 | 但测试全用 8.93，线上是 10.0 |
| `src/fusion.py` / `src/evaluation.py` / `src/loader.py` / `src/indexing.py` | 有覆盖 | 纯函数部分测得不错 |

**三个核心业务模块（Agent / 合同 / 改写）测试覆盖率 = 0。** 这是典型的"只测容易测的"。

### 3.12 部署能力 —— 零

无 Dockerfile、无 `requirements.txt`、无 `.env.example`、无启动脚本、无健康检查、无日志目录。

**实测复现失败过程：**
1. `git clone`
2. 无 `requirements.txt`，不知道装什么
3. 系统 Python 缺 `jieba`/`rank_bm25`/`pytest`
4. 有 `.env` 但无模板，不知道要配哪些变量
5. `uvicorn api:app` 起不来，或起来后第一个问题就 500

**别人无法在 30 分钟内跑起来这个项目。** 这在求职与售前中是致命的 —— 面试官不会花 2 小时帮你配环境。

### 3.13 安全性 —— 三个真问题

#### 🔴 安全-1：真实客户商业数据已提交进 git

```
data/construct/price_history.xlsx    ← 已跟踪
data/structured/price_history.xlsx   ← 已跟踪
```

实测内容包含：真实客户名称（生态岛、丰泰民安、集联光电）、真实水质数据、三层价格（初始报价/约定价/实际结算价）、议价过程备注：

> "对方认为价格太高，通过不断议价谈到最终价格"
> "经商务协商，价格由39元/吨调整至25元/吨"

`.gitignore` 只忽略了 `data/raw/`，但**真正敏感的是 `data/construct/` 与 `data/structured/`**。

**这是售前场景的第一个硬门槛**：企业客户问"你们怎么保证我的水质数据不外泄"，你打开仓库就能看到别人家的成交价与议价记录。

#### 🔴 安全-2：全部业务数据出境到第三方 API

| 数据 | 去向 | 位置 |
|---|---|---|
| 合同全文 | DeepSeek-V3.2（硅基流动） | `api.py:36-41` |
| 客户水质 + 历史成交价 | 进 prompt | `src/agent.py:32` |
| 企业制度原文 | 进 prompt（改写与生成） | `src/query_processing.py:15`、`src/rag.py:30` |

一份工业污水合同通常包含：客户名、水量、单价、违约金、排污指标、厂址。**这些全部明文发到公有云 API。**

对工业企业（尤其国企/央企/园区水务），这是**一票否决项**。当前所有功能，不解决这个，售前走不到 POC。

#### 🟡 安全-3：`allow_dangerous_deserialization=True`

`main.py:30`：

```python
vectorstore = FAISS.load_local(str(index_path), embedding, allow_dangerous_deserialization=True)
```

`index.pkl` 是 pickle 格式。若文件被替换（供应链攻击、内网横向移动），等于任意代码执行。当前索引在 git 中，风险可控但存在。至少应校验文件 hash。

#### 其他安全问题

| 问题 | 位置 |
|---|---|
| `.env` 存在但无 `.env.example`，新人不知要配什么 | 根目录 |
| API Key 通过 `os.getenv` 直接读取，无校验（缺失时启动不报错，首个请求才 500） | `main.py:15`、`api.py:34` |
| 上传文件仅校验扩展名（`.docx`），未校验 MIME / 文件头 / 大小 | `api.py:76-80` |
| 无请求体大小限制 → 可被大文件打爆内存 | `api.py:74-84` |
| 400 错误信息回显文件名（无实际风险，但不规范） | `api.py:79` |

---

## 四、主要问题及风险

### 4.1 🔴 P0 —— 现在就会让演示失败的 bug

#### P0-1｜所有引用来源显示"未知来源"

- **位置**：`src/rag.py:13`
- **代码**：`source = doc.metadata.get('source','未知来源')`
- **数据事实**：全部 35 个 chunk 只有 `source_file`，**无 `source`**
- **实测**：
  ```
  build_context([{'document': Document(page_content='x', metadata={'chunk_id':'F010_C015','source_file':'a.md'}), 'score':1}])
  → '来源：未知来源|F010_C015\n内容：x'
  ```
- **影响**：每次回答的引用都是 `来源：未知来源|F010_C015`。**README 最核心的卖点"可追溯"，在现场是坏的**
- **修复**：改用 `source_file`，并在 `build_context` 中同时输出 `file_id` + `section`（这两个字段全部 chunk 都有）
- **工作量**：30 分钟

#### P0-2｜报价接口的历史案例永远为空

- **位置**：`api.py:43-47`
- **代码**：
  ```python
  history_df = pd.DataFrame()          # 空表！
  app.state.pricing_tool = create_pricing_tool(history_df, limits, 10.0)
  ```
- **实测**：
  ```
  rule_price = 166.67   historical_cases = []
  ```
- **影响**：`/price` 接口的 `historical_cases` **恒为 `[]`**。`notebooks/pricing_analysis.ipynb`（48 cell）做的相似案例匹配，**在 API 里一行数据都没有**
- **附带风险**：即使读了 Excel，`data/construct` 的列名能匹配，`data/structured` 的不能 —— 取决于读哪个文件
- **修复**：启动时读 `data/construct/price_history.xlsx`，读取后断言 `{'COD_mg_L','NH4_N_mg_L','TP_mg_L','initial_quote_yuan_per_t','actual_settlement_price_yuan_per_t'} ⊆ columns`，缺列则**启动即失败**（fail fast 优于静默错误）
- **工作量**：1 小时

#### P0-3｜报价基数线上/测试不一致

- **位置**：`api.py:46` `base_cost=10.0`；`tests/test_pricing.py` 6 处全为 `8.93`
- **影响**：单测全绿，但线上算出的价格与单测验证的算法**不是同一个场景**
- **修复**：`base_cost` 进配置（`configs/pricing.yaml` 或环境变量），测试从同一配置读
- **工作量**：30 分钟

#### P0-4｜测试无法运行 / 6 红

- 无 `requirements.txt`；需手工补装 3 个包才能跑
- **修复后目标**：`20/20 passed`
- **工作量**：半天

### 4.2 🟠 P1 —— 影响可信度与扩展能力

| 编号 | 问题 | 位置 | 影响 |
|---|---|---|---|
| P1-1 | 文档入库逻辑在 notebook，不在代码 | `notebooks/document_processing_win.ipynb`（148 cell） | 加一份制度要手工跑 notebook，不可复现、不可测 |
| P1-2 | metadata schema 4 套不统一 | `data/processed/*.json` | 无法做 metadata 过滤、无法做权限隔离、无法统一展示来源 |
| P1-3 | `chunk_id` 重复静默丢块 | `src/loader.py:19-26`（实测 `F002_C016`×2 → 丢 1 条） | 数据无声丢失，难排查 |
| P1-4 | 索引 hash 只含 mtime | `src/indexing.py:12-16` | 换机器 checkout 必然误判重建，白烧 embedding 费 |
| P1-5 | 合同审查无单条容错 | `src/contract_review.py:83,88` | 1/3 规则失败 → 整份作废，浪费 3 次 LLM 调用费用 |
| P1-6 | 无日志 / 无 trace | 全项目（`import logging` 出现 0 次） | 出问题无法定位，成本无法核算 |
| P1-7 | 业务代码 0 异常处理 | `src/*.py` | 外部抖动 100% 转成 500 |
| P1-8 | 评估集 20 题 / 7 组答案 / 仅覆盖 5 个 chunk | `data/eval/*.json` | 指标无统计意义，无法支撑技术决策 |
| P1-9 | 评估口径不一致 | `evaluate.py:24`（`question`）vs `:100`（`rewritten_query`） | BM25 基线被不公平压低，对比结论不可靠 |
| P1-10 | 缺 Hit@5 | `evaluate.py:143` | Reranker 决策缺关键证据 |
| P1-11 | 生成质量零评估 | 全项目 | 无法回答"答得对不对" |
| P1-12 | 引用未校验 | `src/rag.py:20-36` | LLM 可编造 chunk_id，无法发现 |
| P1-13 | RRF 权重无依据 | `src/fusion.py:1` | 0.5/1.0 是拍的，且与 README 描述不符 |
| P1-14 | 真实客户数据进 git | `data/construct/`、`data/structured/` | 售前一票否决风险 |
| P1-15 | Agent 无工具循环 / 无错误恢复 | `src/agent.py:35-45` | 只处理第 1 个 tool_call；工具报错即 500 |
| P1-16 | 规则库双版本，改进版未启用 | `contract_rules.json` vs `contract_rules_win_rebuild.json` | `api.py:82` 加载旧版；新版 `review_question` 全部不同、更完善 |
| P1-17 | 报价历史两份、schema 冲突 | `data/construct/` vs `data/structured/` | 数据源不确定，结果不可复现 |

### 4.3 🟡 P2 —— 工程卫生

| 问题 | 位置 |
|---|---|
| `FETCH_HEAD`（0 字节）被 git 跟踪 | 根目录 |
| `notebooks/` 9 个文件进 git，含 `Untitled.ipynb`、`Untitled1.ipynb`、`review.ipynb`（4 cell）、`langgraph_lesson_01.ipynb`（2 cell） | `notebooks/` |
| `.ipynb_checkpoints` 目录 10 个备份文件（未跟踪但存在） | `notebooks/.ipynb_checkpoints/`、`src/.ipynb_checkpoints/`、`docs/.ipynb_checkpoints/` |
| 未提交的脏改动 | `api.py`、`app.py` 有修改未提交 |
| 未跟踪产物 | `data/reports/`、`test_pricing.py`、`notebooks/review.ipynb`、`notebooks/langgraph_lesson_01.ipynb` |
| 设计文档 3-8 节只有标题无内容 | `docs/agent_v02_design.md:93-103`（`## 3. 为什么普通 RAG 不够` 后直接跳到 `## 4`） |
| 空目录 | `configs/` |
| `requirements` 缺失导致 `pip list` 与实际环境脱节 | 根目录 |
| 根目录混放测试脚本 | `test_pricing.py`（0 断言）、`main_test_pricing.py` |

---

## 五、功能发展方向

### 5.1 九个方向的商业价值评估

| 方向 | 商业价值 | 技术难度 | 数据就绪度 | ROI | 判断 |
|---|---|---|---|---|---|
| ① 知识库 RAG | 中 | 低（已完成 70%） | 中（35 chunk 太少） | 中 | **做，但定位为"底座"而非"产品"** |
| ② 合同审核 Agent | **高** | 中 | 差（3 条规则） | **高** | **重点做** |
| ③ 报价 Agent | **最高** | 中 | **好**（真实成交价） | **最高** | **第一优先** |
| ④ 客户水质档案查询 | 高 | 低 | 中 | 高 | **做，与③合并** |
| ⑤ 水质异常分析 | 中高 | **高**（需工艺模型） | 差 | 低 | **不做** |
| ⑥ 客户需求分析/商务辅助 | 中 | 中 | 差 | 中 | 缓 |
| ⑦ 多 Agent 协作 | 低 | 高 | — | **负** | **不做** |
| ⑧ 私有化部署 | **极高（是门票）** | 中 | — | **必要非收益** | **必须做** |
| ⑨ 数据接入/系统集成 | 高 | 高 | 差 | 中 | 缓（需客户配合） |

### 5.2 逐项判断依据

#### ① 知识库 RAG：是底座，不是产品

**判断依据**：企业知识库问答这个品类在 2026 年已难单独售卖，客户预期是"这不就是个 ChatGPT 套壳吗"。35 个 chunk 更不构成壁垒。

**真实价值**：为 ②③ 提供检索能力 —— 合同审查需检索"同类条款历史处理方式"，报价需检索"制度中关于超标收费的规定"。

**行动**：把 RAG **降级为 infrastructure**，停止把它当主产品打磨。

#### ② 合同审核：痛点最真，但门槛在"规则库"

**为什么价值高：**
- 痛点明确："法务看一份合同 2 小时" → "AI 初审 1 分钟，人只复核标红项"
- 交付物明确：Word 报告（`export_contract_report` 已实现）
- 可量化：审查条款数、发现风险数、节省工时

**真正的壁垒不是 LLM，是规则库。** 当前 3 条规则（`data/rules/contract_rules.json`）是玩具级。一份工业污水合同应查：

1. 接收标准是否与制度一致（COD / NH4-N / TP / SS / pH 限值）
2. 超标处理机制与计价规则是否闭环
3. 拒收权条款是否存在
4. 违约与免责是否对等
5. 结算周期与水质争议处理（第三方检测？谁付费？）
6. 环保责任划分（危废认定、处置费用承担）
7. 保密与数据使用
8. 合同期限与调价机制

**这 8 类展开是 30-50 条规则。做出来它就是资产** —— 因为这是行业 know-how，竞品抄不走。**这才是"懂业务的 AI 工程师"的护城河。**

**风险提示**：合同审查是高风险场景。AI 说"符合要求"但实际有坑，责任归属需明确。产品设计必须是"辅助初审 + 人工终审"，且每个结论必须带原文证据（`ContractReviewResult.evidence` 字段已做对）。

#### ③ 报价 Agent：ROI 最高，且已有真实数据

**为什么第一优先：**

1. **有真实数据**：7-8 个真实案例，含 `initial_quote / agreed_price / actual_settlement` 三层价格
2. **有真实痛点**：`docs/agent_v02_design.md` §2.2 已准确识别 —— "固定公式算出 148 元/吨，但市场处置价可能只有几十元，报价直接失去可行性"
3. **决策链短**：输入水质 → 输出报价区间 + 依据，无需多部门协同
4. **可量化**：报价耗时从 2 小时 → 10 分钟；偏差率可历史回测
5. **demo 最直观**：输入 6 个数字，3 秒出带依据的报价，任何人 10 秒懂价值

**但当前实现有一个致命认知缺口**：

`src/pricing.py:20`
```python
rule_price = round(base_cost * max(max_ratio, 1.2), 2)
```

这是**单指标最大倍数 × 基数**。真实业务是"多指标综合负荷 + 水量 + 客户 + 竞争替代方案"。

**注意：这不是 bug，是定位问题。** `rule_price` 应被明确定义为"**制度测算价（下限锚点）**"，而非"报价"。`src/agent.py:21-23` 的 system prompt 已正确写了"规则计算价格不等于最终商务报价" —— 但这个 prompt 掩盖了一个产品设计缺失：**没有"从制度价到商务价"的方法论**。

**真正的下一步（不是加更多指标）：**

> 从 7 个历史案例反推"成交价 / 制度价"的比值分布，形成**折扣区间模型**（例如：水质超 3 倍以上的客户，成交价通常是制度价的 15-25%），并在回答中给出"制度价 X，历史同类成交区间 Y-Z，建议谈判区间 …"

**这件事用现有 7 行数据就能做**，不需要新模型、不需要更多数据。且它把"算一个数"升级为"给一个决策建议" —— **这是从工具到助手的质变**。

#### ④ 客户水质档案：应与③合并，不单独做

本质是 ③ 的数据层。正确的代码点是：

```
客户 customer
  └─ 送样记录 sample（日期、水质指标、检测报告）
       └─ 报价 quote（制度价、初始报价、成交价、结算价）
            └─ 合同 contract
```

这个结构一旦建立，③④⑥ 全部受益：报价时自动带出"该客户历史 3 次送样趋势"，客户需求分析时自动带出"该客户价格敏感度"。

**这才是该建的"数据库 schema"。关键问题不是"要不要上 Postgres"，而是"数据模型长什么样"。**

#### ⑤ 水质异常分析：不要做，这是陷阱

**为什么不做：**

1. 真实的"水质异常分析"是**工艺问题**：进水 COD 从 300 涨到 1083，是上游哪家排的？对活性污泥冲击多大？需多少稀释水？—— 需要**工艺机理模型 + 在线监测数据**，不是 LLM 能做的
2. 手上数据是**离线检测报告**，不是在线时序数据。没有时序数据，"异常检测"无从谈起
3. `f018_documents.json` / `f021_documents.json` 实际是一次性的**混合水质影响分析**（Excel 转文本），属"工艺计算"，写 Python 函数比用 LLM 更准
4. 硬做的输出会是"COD 偏高，建议关注" —— **这种废话对客户是负价值**

**替代做法（有价值且能立刻做）**：做"**水质异常时的流程指引 + 重新报价**"。

即：检测值超接收标准 → 查制度该走何流程（拒收？协商？）→ 按新水质重算制度价 → 给出历史同类超标案例成交价。

**这不叫"异常分析"，叫"异常处置 SOP 助手"，但真的有用，且素材已全部具备。**

#### ⑥ 客户需求分析/商务辅助：缓

依赖 ③④ 的数据层先建好。当前没有客户交互记录、没有需求描述文本，做出来只能是空转。

#### ⑦ 多 Agent 协作：明确不做

**理由：**
- 没有需要协作的复杂任务，三条链路彼此独立
- 多 Agent 的失败模式远多于单 Agent（通信开销、循环、责任不清）
- **面试时讲多 Agent 架构、代码只有一个 for 循环，会被立刻戳穿**
- 客户不关心几个 Agent，只关心"报价准不准、合同漏没漏"

**唯一合理的将来场景**：客户准入评估 —— 水质 Agent + 合规 Agent + 商务 Agent 并行评估同一客户，汇总出结论。但要等数据层建好、单 Agent 稳定之后再谈。

#### ⑧ 私有化部署：不是"方向"，是"门票"

**这条单独强调：不解决，前面所有功能在企业客户面前都过不了第一关。**

具体要做：

1. **本地 Embedding**：`BAAI/bge-m3` 用 `sentence-transformers` 本地跑（约 2GB 显存，CPU 可跑但慢）
2. **本地 LLM**：vLLM 或 Ollama 跑 Qwen2.5-32B / DeepSeek-R1-Distill-32B 级别
3. **验证"无外网可运行"**：断网跑通问答 + 报价 + 合同审查全流程

技术难度不高（都是现成方案），但**它是"我能交付企业 AI 方案"的证明**。售前最常被问的一句话是"能不能不出内网" —— 必须能立刻答"能，我做过"。

#### ⑨ 数据接入：先不碰

需客户配合（数据库权限、接口文档、网络策略），非单方可推进。先在方案书里画出来，等有真实客户再落地。

### 5.3 最终结论：最值得投入的三个方向

#### 🥇 第一：报价助手（含客户水质档案）

- **为什么**：真实数据已具备、痛点最痛、决策链最短、demo 最直观、可量化收益
- **要做的不是加功能，而是补三层**：
  1. **数据层**：SQLite 建 `customer / sample / quote` 三张表，替代两份冲突的 Excel
  2. **方法论**：从 7 个案例反推"制度价 → 成交价"折扣区间，输出**建议谈判区间**而非单一数字
  3. **交互层**：多轮补全缺失指标（手写 ReAct 循环），输出带依据的报价单

#### 🥈 第二：合同审查（规则库是护城河）

- **为什么**：痛点最真、交付物明确、规则库是可积累的行业资产、适合做付费试点
- **要做的**：
  1. 规则库从 3 条扩到 30 条，**按"水质/价格/责任/结算/合规"五类组织**
  2. 单条容错 + 结构化输出重试
  3. 报告升级：风险分级（高/中/低）+ 汇总页 + 可直接采纳的条款文本
  4. **加"合同对比"**：上传新旧两版，标出变更点及影响 —— 这个功能客户会立刻买单

#### 🥉 第三：知识库 RAG 作为"可评估的检索底座"

- **为什么**：单独卖不动，但是 ②③ 的能力来源；且**评估方法论本身就是可展示的能力**
- **要做的不是加 reranker，而是**：
  1. 评估集扩到 50-100 题，覆盖全部 35 个 chunk
  2. 补 Hit@5，**用数据决定要不要 reranker**
  3. 把"引用校验"做成机制（不只是 prompt 要求）
  4. 输出一份《检索方案选型报告》 —— **这份报告在售前场景比代码值钱**

#### ❌ 明确不做

- 多 Agent 协作
- MCP
- 水质异常预测模型
- Redis
- 独立评估平台
- Reranker（**先补 Hit@5 再说**）

---

## 六、未来三个月开发路线

> **假设**：每周投入 12-15 小时
> **总原则**：第 1 个月只做减法不做加法

### 6.1 第 1 个月：把"能跑"变成"可信"（不加任何新功能）

| 周 | 任务 | 完成标准 |
|---|---|---|
| W1 | **修 P0 三连**：引用来源、报价历史为空、`base_cost` 一致 | ① `/ask` 返回 `sources` 含真实 `source_file`+`section` ② `/price` 返回非空 `historical_cases` ③ `base_cost` 从配置读，测试与线上同源 |
| W1 | **工程底座**：`requirements.txt` + venv + `ruff` + `src/__init__.py` + 删死代码 | 新机器 `git clone && pip install -r requirements.txt && pytest` **20/20 全绿**；`ruff check .` 零 error |
| W2 | **测试补齐**：agent 循环、合同容错、pricing 列契约、引用校验 | 核心模块覆盖率 ≥ 60%；6 个新测试全绿 |
| W2 | **异常与日志**：`logging` + `exception_handler` + LLM 超时重试 | 断网调 `/ask` 返回 503 而非 500 堆栈；日志可按 `request_id` 串起全链路 |
| W3 | **数据层**：SQLite 五张表 + 迁移脚本 + 从 Excel 导入 | 报价走 DB 而非 Excel；`sqlite3 app.db "select * from quote"` 能查到全部历史 |
| W3 | **安全**：客户数据移出 git（`git rm --cached` + `.gitignore`），清洗历史或换仓库 | `git ls-files data/` 不含客户数据 |
| W4 | **评估扩充**：评估集 → 50 题覆盖全部 chunk；补 Hit@5 / Recall@10 | `scripts/eval_retrieval.py` 输出 JSON；能回答"该不该上 reranker" |
| W4 | **CI**：GitHub Actions 跑 pytest + ruff + eval 阈值 | PR 上能看到绿色 check |

**第 1 个月结束时应该能说：**
> "别人 clone 下来 5 分钟能跑，测试全绿，指标有 50 题基线，客户数据不在仓库里。"

**核心心态：一个功能都不加。忍住。这是最难的一个月。**

### 6.2 第 2 个月：把"报价"做成真正能演示的产品

| 周 | 任务 | 完成标准 |
|---|---|---|
| W5 | **折扣区间模型**：从 7 个案例反推 制度价→成交价 关系 | 输出"制度价 X / 历史同类成交区间 Y-Z / 建议区间"三段式结论 |
| W5 | **多轮补全**：手写 ReAct 循环（不用 LangGraph） | 缺氨氮时主动追问；补全后重算；最多 3 轮 |
| W6 | **报价单生成**：Word/PDF 报价单（客户名、水质、依据、价格、有效期） | 一键下载，格式可直接发客户 |
| W6 | **客户档案页**：Streamlit 能查客户历史送样与报价趋势 | 输入客户名 → 看到时间线 + 价格变化 |
| W7 | **合同规则库扩容**：3 → 30 条，五类组织 | 一份真实合同能审出 ≥ 8 个问题，每条有原文证据 |
| W8 | **合同对比**：新旧两版标出变更 | 输出变更清单 + 影响说明 |
| W8 | **demo 录制**：3 分钟视频，讲清"痛点→操作→结果→价值" | 发给非技术朋友，他能复述价值 |

### 6.3 第 3 个月：把"能演示"变成"能交付"

| 周 | 任务 | 完成标准 |
|---|---|---|
| W9 | **Docker 化**：Dockerfile + compose（api + ui + db） | 一条 `docker compose up` 起全套 |
| W9 | **鉴权与限流**：API Key + 简单配额 | 无 key 返回 401；超配额返回 429 |
| W10 | **私有化验证**：本地 embedding（sentence-transformers）+ 本地 LLM（Ollama） | **拔网线**跑通问答 + 报价 + 合同审查 |
| W10 | **可观测**：延迟 / Token / 成本 三项统计 + 简单看板 | 能回答"昨天花了多少、慢在哪一步" |
| W11 | **方案书**：10 页（背景/痛点/架构/评估数据/私有化/实施/报价/风险） | 能给一个不懂技术的厂长讲明白 |
| W12 | **真实用户测试**：找 2-3 个业务同事试用，收集 20 条反馈 | 有反馈记录，修掉 Top 3 问题 |
| W12 | **骨架重整**：`scripts/` 目录、README 重写（5 分钟启动 + 架构 + 评估数据） | 新人 30 分钟能跑通并理解架构 |

### 6.4 三个月后的目标状态

**一个可以给企业客户做 POC 的系统 + 一份方案书 + 一段 demo 视频 + 一套评估数据。**

**这才叫"解决方案案例"，而不是"学习项目"。**

---

## 七、个人学习路线

### 7.1 能力现状（严格评估）

**结论：目前是"能跑通端到端链路的中级脚本开发者"，不是"AI 应用工程师"。**

不要被"用了 LangChain / FAISS / FastAPI"误导。逐项打分（对标"能独立交付企业 AI 应用"）：

| 能力 | 评分 | 依据（代码证据） |
|---|---|---|
| Python 语法 | **7/10** | 会用 pathlib / 推导式 / f-string / 部分类型标注 |
| Python 工程化 | **2/10** | 无 venv、无依赖声明、无日志、无异常、无 lint、拼写错误进变量名 |
| 面向对象 / 模块化 | **4/10** | 会切模块（loader/retrieval/fusion 分得好），但**全项目 0 个 class**，`create_pricing_tool` 用闭包 |
| API 设计 | **5/10** | 能写 FastAPI 接口，但无 `response_model`、无鉴权、无错误码、无版本 |
| 数据库 | **0/10** | 零数据库经验，Excel 当数据库 |
| RAG 原理 | **7/10** | **手写 RRF / hit@k / MRR，理解融合与评估** ← 明显强项 |
| Embedding / 检索 | **6/10** | 知道 bge-m3、知道 BM25 与向量的差异；但不懂 embedding 维度/归一化/距离度量选择，jieba 未去停用词 |
| 分块策略 | **3/10** | 分块在 notebook，chunk 38→1142 无控制，表格未自然语言化 |
| Agent 架构 | **3/10** | 单轮单工具，无循环、无状态、无错误恢复。**不算掌握 Agent** |
| Function Calling | **5/10** | 会用 `bind_tools`，但不懂 JSON Schema 生成细节、并行调用、失败重试 |
| MCP | **1/10** | 知道概念，无实践（当前也不需要） |
| LangGraph | **1/10** | notebook 仅 2 cell，只 import 了 |
| 模型评估 | **6/10** | **有评估意识且做了公平实验设计** ← 强项；但评估集太小、无生成质量评估 |
| 部署运维 | **0/10** | 零 |
| 企业方案设计 | **4/10** | `docs/agent_v02_design.md` 业务分析写得不错（但 §3-8 空白）；技术方案未成型 |

**综合定位：**

> 处于 **"RAG 应用开发者（入门偏上）"** 阶段。
> 距"能独立交付企业 AI 应用"还差：**工程化 + 数据库 + Agent 真正掌握 + 部署**。
> 距"AI 解决方案工程师"还差：**私有化部署经验 + 方案书能力 + 客户沟通**。

### 7.2 一个重要的正面判断：技术品味高于技术水平

**证据：**

1. 没有盲目上 reranker，而是先做评估（README §21）
2. 固定 `rewritten_query` 让对比公平（README §7）
3. 写了 `failure_cases.md` 记录系统边界
4. 在 `docs/agent_v02_design.md` §2.2 准确识别出"固定公式算出的价格会超过市场价"这个真实业务矛盾

**这四点比会写代码更难得，也是可教的部分。技术水平 3 个月能补，技术品味 3 年不一定有。**

### 7.3 第一阶段：必须掌握的基础能力（4-6 周）

> **目标：从"能跑"到"能交付给别人跑"**

#### 1. Python 工程化

| 项 | 内容 |
|---|---|
| **为什么** | 现在别人跑不起来你的项目，这是所有问题的根源 |
| **学什么** | `venv`/`uv`、`requirements.txt` 与 `pyproject.toml` 的区别、`pip-compile` 锁版本、`ruff`+`black`+`pre-commit`、`logging`（不是 print）、`pathlib`/`dataclass`/`Enum`/`typing.Protocol`、`__init__.py` 与包结构 |
| **实操** | ① 给本项目建 venv + requirements + ruff 配置 ② 全项目 print → logging ③ 删全部注释代码 ④ 修所有拼写错误 |
| **验收标准** | **新机器 `git clone && python -m venv .venv && pip install -r requirements.txt && pytest` 一次通过，零手工干预**；`ruff check .` 零 error；日志含 `request_id` |

#### 2. 面向对象与模块化

| 项 | 内容 |
|---|---|
| **为什么** | 全项目 0 个 class。报价工具用闭包（`src/tools.py:4`），一旦要加缓存/配置/多实例就崩 |
| **学什么** | class 与方法、`@dataclass`、`__init__` 依赖注入、继承与组合的取舍（**优先组合**）、`abc.ABC`、Pydantic BaseModel 作为数据载体 |
| **实操** | 把 `PricingService` 写成 class：`__init__(self, repo: QuoteRepository, config: PricingConfig)`；把 `create_pricing_tool` 的闭包换成 class method |
| **验收标准** | 能解释"为什么用组合不用继承"；把 `history_df` 换成注入的 `QuoteRepository` 接口后，测试可传 fake repo 而不碰 Excel |

#### 3. 异常处理与配置管理

| 项 | 内容 |
|---|---|
| **为什么** | 业务代码 0 处 try/except，LLM 抖一下就 500 |
| **学什么** | 自定义异常层级（`AppError` → `LLMError`/`DataError`/`ValidationError`）、`raise ... from e`、FastAPI `exception_handler`、`pydantic-settings` 读配置、环境隔离（dev/prod） |
| **实操** | 建 `src/errors.py` + `src/config.py`；LLM 调用统一包装 `call_llm(prompt, timeout=60, retries=2)`；`base_cost`/`model`/`k` 全部进 `configs/app.yaml` |
| **验收标准** | 断网调 `/ask` → `503 {"error":"llm_unavailable","request_id":"..."}`，**不含堆栈**；`grep -r "print(" src/` 为 0 |

#### 4. Pytest 与测试设计

| 项 | 内容 |
|---|---|
| **为什么** | 6 红 14 绿；三个核心模块 0 测试 |
| **学什么** | `fixture`（含 `scope`）、`tmp_path`、`monkeypatch`、`parametrize`、`pytest.raises`、`pytest-cov`、**如何用 fake 替代 LLM**（不要真调 API） |
| **实操** | 给 agent / contract_review / query_processing 各写 3 个测试；写 `FakeLLM` fixture 返回预设响应；跑 `pytest --cov=src` |
| **验收标准** | 20/20 全绿 + 新增 ≥ 9 个测试；`src/` 覆盖率 ≥ 60%；**测试过程零外部 API 调用** |

#### 5. Git 卫生

| 项 | 内容 |
|---|---|
| **为什么** | 真实客户数据在仓库；`FETCH_HEAD` 被跟踪；9 个 notebook 进 git |
| **学什么** | `.gitignore` 模式、`git rm --cached`、分支策略、Conventional Commits、**`git filter-repo` 清洗历史** |
| **实操** | 把 `data/construct`、`data/structured`、`data/faiss_index` 移出跟踪；删 `FETCH_HEAD`；notebook 移到 `notebooks/exploration/`；清洗历史中的客户数据 |
| **验收标准** | `git ls-files data/` 只剩 `eval/` 与 `rules/`；新 clone 无客户数据 |

**阶段验收总标准：**

> 把仓库链接发给一个陌生开发者，**他不问你任何问题，30 分钟内跑通三个功能**。
> 达不到这条，不要进入第二阶段。

### 7.4 第二阶段：能独立开发企业 AI 应用（6-10 周）

> **目标：从"搭 pipeline"到"设计并优化系统"**

#### 1. RAG 深度（不是广度）

| 项 | 内容 |
|---|---|
| **为什么** | 检索"能跑"但参数是拍的（RRF 权重 0.5/1.0 无依据、jieba 未去停用词、chunk 38-1142 无控制） |
| **学什么** | ① 分块策略对比：固定长度 / 递归字符 / 按标题 / 语义分块，各自适用场景 ② 表格与结构化内容处理（转自然语言 vs 保留原格式）③ metadata 设计（为什么 `section` 拼进检索文本能提升召回）④ BM25 参数（k1/b）与中文分词/停用词 ⑤ 距离度量（cosine vs L2）与归一化 ⑥ reranker 原理（cross-encoder vs bi-encoder）及何时值得 |
| **实操** | ① 写 `src/ingest.py` 把 notebook 解析逻辑代码化，**新增一份 docx 一条命令入库** ② 做 3 组分块实验（recursive 256/512/按标题），各跑一次 50 题评估，出对比表 ③ 把 `build_retrieval_documents`（`src/retrieval.py:26`）接上，对比接前接后的 Hit@3 ④ 补 Hit@5 后决定 reranker |
| **验收标准** | 能拿出表："分块策略 A/B/C 的 Hit@3 分别是 X/Y/Z，我选 C，因为…"；**每个参数变更都有前后指标**；新增文档入库 < 5 分钟且不需改代码 |

#### 2. 模型评估（相对强项，继续加深）

| 项 | 内容 |
|---|---|
| **为什么** | 20 题只覆盖 5/35 个 chunk；无生成质量评估 |
| **学什么** | ① 检索指标：Hit@k / Recall@k / MRR / nDCG 的区别与选用 ② 生成指标：忠实度、答案相关性、引用准确率 ③ LLM-as-Judge 的做法与陷阱（位置偏见、长度偏见）④ 评估集构建方法（按意图分层、hard negative 挖掘）⑤ 回归测试与指标阈值 |
| **实操** | ① 评估集 → 50-100 题，**每题标注意图类别 + relevant chunk_ids，覆盖全部 35 chunk** ② 写 `scripts/eval_generation.py`：对每个答案检查 ① 引用 chunk 是否在 context 内 ② 答案是否被 context 支持（LLM judge）③ 人工抽检 20 条 |
| **验收标准** | 一份 JSON 报告含：Hit@3/@5、MRR、引用准确率、忠实度、按意图分类的分解结果；**能指着某个数字说"这是怎么来的、误差多大"** |

#### 3. 数据库与数据建模（最大空白）

| 项 | 内容 |
|---|---|
| **为什么** | 零数据库经验，这会是面试硬伤 |
| **学什么** | ① 关系建模：实体、主外键、一对多、规范化 ② SQL：JOIN / GROUP BY / 子查询 / 索引 ③ 事务与 ACID ④ 迁移（Alembic 或手写 SQL）⑤ SQLAlchemy 2.0 ORM（或先用原生 sqlite3 打基础） |
| **实操** | 设计并实现 5 张表：`customer`、`sample`、`quote`、`contract_review`、`qa_log`；写导入脚本合并两份 Excel；把 `api.py:43` 的空 DataFrame 换成 repository 查询 |
| **验收标准** | 能写出"查某客户近半年平均成交价 vs 制度价"的 SQL；报价链路全走 DB；`qa_log` 有真实数据可用于挖 badcase |

#### 4. Agent 真正掌握

| 项 | 内容 |
|---|---|
| **为什么** | 现在的实现不叫 Agent，叫"单次工具调用" |
| **学什么** | ① ReAct 循环原理（Thought/Action/Observation）② 工具调用的错误恢复（把异常回灌给 LLM）③ 参数校验与追问策略 ④ 循环终止条件、max_iterations、成本护栏 ⑤ 并行工具调用 ⑥ 结构化输出失败重试 |
| **实操** | **不用任何框架**手写 `AgentRunner`（约 80 行）：`while iterations < 3: response = llm(messages); if no tool_calls: break; execute tools; append results`，并处理工具异常 → 回灌。跑通"缺氨氮时主动追问 → 用户补充 → 重算" |
| **验收标准** | 输入"COD 8000 帮我报价" → 系统追问氨氮/总磷 → 补充后输出报价；输入非法值（负数）→ 说明原因而非崩溃；**能画出手写循环的状态图** |

#### 5. Function Calling 原理

| 项 | 内容 |
|---|---|
| **为什么** | 会用 `bind_tools` 但不懂底层，面试会露馅 |
| **学什么** | ① Pydantic model → JSON Schema 的映射规则 ② `tool_calls` 数据结构（id/name/args）③ 为什么需要 `ToolMessage` 且必须带 `tool_call_id` ④ 并行 vs 串行调用 ⑤ 各家模型对 schema 的支持差异 |
| **实操** | 打印 `llm.bind_tools([tool]).invoke(...)` 的原始响应，逐字段解释；手写一个 JSON Schema 不经 `@tool` 装饰器直接传给 API |
| **验收标准** | 能解释"如果 LLM 返回的 args 少了必填字段，LangChain 在哪一层报错、你怎么处理" |

**阶段验收总标准：**

> 能独立完成"新来一批客户数据 → 入库 → 重建索引 → 跑评估 → 发现指标下降 → 定位是分块还是检索参数问题 → 修复 → 指标回升"这个完整闭环，**不靠猜**。

### 7.5 第三阶段：能设计、交付、部署企业级方案（8-12 周）

> **目标：从"开发者"到"解决方案工程师"**

#### 1. 部署与运维

| 项 | 内容 |
|---|---|
| **为什么** | 零部署能力 = 无法交付 |
| **学什么** | ① Docker 分层缓存、多阶段构建、非 root 用户 ② docker-compose 编排 ③ 反向代理（Nginx/Caddy）④ 环境变量与 secret 管理 ⑤ 健康检查与优雅关闭 ⑥ 日志收集（文件 + stdout） |
| **实操** | 写 Dockerfile + compose；加 `/health` `/ready`；给 api 加 `--workers` 与 graceful shutdown |
| **验收标准** | 一台干净 Linux 上 `docker compose up -d` 后三功能可用；`docker compose down` 无残留；容器内 `whoami` 不是 root |

#### 2. 私有化部署（门票）

| 项 | 内容 |
|---|---|
| **为什么** | 工业企业第一条要求就是数据不出内网 |
| **学什么** | ① 本地 Embedding：`sentence-transformers` + bge-m3 ② 本地 LLM：Ollama 或 vLLM ③ 量化（GPTQ/AWQ/GGUF）对质量与显存的影响 ④ 显存估算 ⑤ 离线模型分发 |
| **实操** | 用 Ollama 跑 Qwen2.5-14B/32B + 本地 bge-m3，**拔网线**跑通全流程；对比本地 vs API 的答案质量（用你的 50 题评估集） |
| **验收标准** | 完全断网下三功能全通；有一份"本地 vs 云端"的质量/成本/延迟对比表；**能直接回答客户"能不能不出内网"** |

#### 3. 可观测性与成本

| 项 | 内容 |
|---|---|
| **为什么** | 现在无法回答"花了多少钱、慢在哪" |
| **学什么** | 结构化日志、链路追踪（`request_id`）、Token 计数与计价、延迟分位（P50/P95）、简单指标聚合 |
| **实操** | 每次 LLM 调用记录 `{request_id, stage, model, prompt_tokens, completion_tokens, latency_ms, cost}`；写脚本汇总日报 |
| **验收标准** | 能回答"上周总成本多少、P95 延迟多少、最慢哪个环节、哪个问题最常被问" |

#### 4. 企业级 AI 方案设计（售前核心能力）

| 项 | 内容 |
|---|---|
| **为什么** | 这是"解决方案工程师"与"开发者"的分界线 |
| **学什么** | ① 需求调研方法（不问"你要什么功能"，问"现在这个流程几步、几个人、多久"）② 数据盘点与可行性判断（**敢于说不能做**）③ PoC 设计（范围、周期、验收标准）④ 评估报告写法（用数字说话）⑤ 方案书结构（背景/痛点/架构/评估/实施/报价/风险）⑥ 数据合规与安全方案 |
| **实操** | 给本项目写 10 页方案书；模拟 30 分钟客户宣讲（录音自查）；写"如果客户说'我们数据不能出内网'我该怎么答"的话术 |
| **验收标准** | 方案书里每个技术选择都有"为什么"和"代价"；能明确说出 3 个"这个场景我不建议用 AI"的理由；**能用非技术语言向上汇报** |

#### 5. 工程化收尾

| 项 | 内容 |
|---|---|
| **学什么** | ① 性能优化（缓存、并发、批处理）② 限流与配额 ③ 数据备份与恢复 ④ 版本升级策略 |
| **验收标准** | 10 并发下 P95 < 15s；有限流；数据库有备份脚本 |

**阶段验收总标准：**

> 能独立完成：客户需求 → 数据评估 → PoC → 评估报告 → 方案书 → 私有化部署 → 培训交付。
> 且能在客户质疑时（"数据安全怎么保证""AI 会不会瞎说""这跟我买个 ChatGPT 有啥区别"）给出有依据的回答。

### 7.6 学习资源建议

**不要做的事**：不要再刷 LangChain 教程、不要买"大模型全栈"课、不要追新框架。

**该做的：**

| 主题 | 建议 |
|---|---|
| Python 工程化 | 直接读 `ruff` / `pytest` / `pydantic` 官方文档（各 1 小时可通读） |
| RAG | 精读已在用的 `rank_bm25` 与 `langchain` FAISS 包装源码（都很短）；Anthropic 的 Contextual Retrieval 博文 |
| 评估 | 读 RAGAS 的指标定义（不一定要用，但要理解它如何定义忠实度） |
| 数据库 | SQLite 官方文档 + 《SQL 必知必会》（薄，2 天） |
| 部署 | Docker 官方 Get Started（半天） |
| Agent | 手写 ReAct，然后读 LangGraph 的 "why" 文档（不是 API 文档） |

**最重要的学习方式：把三个月路线做完。这个项目的改造过程本身就是最好的教材。**

---

## 八、职业竞争力评价

### 8.1 这个项目有求职价值吗？

**有，但当前版本的定位是"学习项目"，不是"交付案例"。**

| 维度 | 招聘方预期（AI 应用/解决方案岗） | 当前状态 |
|---|---|---|
| 有没有真实场景 | ✅ 有，工业污水，非玩具 | ✅ 达标 |
| 能不能跑起来 | 必须能 | ❌ 跑不起来（无依赖文件、测试红） |
| 有没有评估 | 必须能说出指标 | ⚠️ 有但样本太小（20 题 / 5 chunk） |
| 有没有工程化 | 必须有 | ❌ 几乎为零 |
| 有没有部署 | 必须有（岗位核心） | ❌ 零 |
| 有没有数据层 | 必须有 | ❌ 零 |
| 明不明白取舍 | 高级岗必考 | ✅ **明显强于同龄人** |
| 能不能讲清业务价值 | 售前必考 | ⚠️ 有素材但没提炼 |

**路径判断：**

- **现在投简历** → 会被归类为"自学过 RAG 的初级"
- **完成第 1 个月工程化重构后** → 可定位"有真实场景经验的中级 AI 应用工程师"
- **完成 3 个月路线后** → 可冲"AI 解决方案工程师"

### 8.2 哪些功能可以成为简历亮点？

#### ⭐ 亮点 1：手写混合检索 + 公平评估（最强）

> "在 35 chunk 的企业制度语料上构建 BM25 + FAISS 混合检索，**手写 RRF 融合算法**（未使用框架封装），并设计**固定 rewritten_query 的评估协议**以消除 LLM 改写波动对对比实验的干扰，将 MRR@3 从 58.33% 提升至 65.00%。"

**为什么强**：`固定 rewritten_query` 这个细节，是真做过实验的人才会想到的。面试官听到这句就知道不是抄的。

#### ⭐ 亮点 2：拒绝过度工程的技术判断

> "评估后**主动决定不引入 Reranker**，因为需先区分是 Recall 问题还是 Ranking 问题；同时评估过 LangGraph 与 MCP，判断当前单工具单客户端场景引入只增加协议层不增加能力，故延后。"

**为什么强**：这是"高级工程师"与"会用框架的人"的分水岭。多数候选人只说"我用了 X"，能说"我评估了 X 但决定不用，因为…"的极少。

#### ⭐ 亮点 3：结构化输出 + 规则驱动的合同审查

> "基于 Pydantic + `with_structured_output` 实现合同条款审查，将领域知识编码进 Schema 描述（如 COD→COD_mg_L 的指标名映射），输出带原文证据的结构化结果（符合/问题/无法判断三态），并生成 Word 审查报告。"

亮点在"**原文证据**"与"**三态设计**" —— `Literal["符合要求","存在问题","无法判断"]` 里的"无法判断"是专业设计（避免模型硬编）。

#### ⭐ 亮点 4：报价工具 + 历史案例匹配

> "将非标准化报价问题拆解为'制度测算价 + 历史相似案例检索'两层：规则层按多指标倍数关系计算制度价，检索层按相对偏差距离匹配 Top-3 历史成交案例，并明确区分'制度价'与'商务报价'的边界。"

亮点在"**明确区分制度价与商务报价**" —— 说明懂业务边界，不是纯技术人。

#### ⚠️ 不能当亮点的（会被反杀）

| ❌ 不要写 | 原因 |
|---|---|
| "使用 LangChain 构建 RAG 系统" | 太泛，人人都会 |
| "使用 FastAPI 提供 3 个接口" | 会被问"有鉴权吗""有并发控制吗"，答不上 |
| "使用 Streamlit 做前端" | 原型工具，不算亮点 |
| "三模块一体化 Agent 平台" | **会被问"你的 Agent 怎么编排多工具"，你只有一个工具** |
| "支持多 Agent 协作" | 代码里没有 |

### 8.3 哪些技术能力还不足以通过技术面试？

按"被问倒概率"排序：

| 缺口 | 面试官会怎么问 | 现在的回答（危险） |
|---|---|---|
| **部署** | "这个系统怎么部署到客户环境？" | 只能说"本地 uvicorn 起" ❌ |
| **数据库** | "报价历史怎么存的？并发写入怎么办？" | "用 Excel" ❌ 直接出局 |
| **Agent** | "工具调用失败怎么处理？怎么防无限循环？" | 代码只调一次工具，没有循环 ❌ |
| **RAG 参数** | "RRF 权重 0.5/1.0 怎么定的？" | **"拍的"** ❌ 必须有答案 |
| **分块策略** | "为什么这么切？chunk 从 38 到 1142 字符合理吗？" | 分块在 notebook，没做过对比 ❌ |
| **生成质量** | "怎么知道回答是对的？" | "有引用 chunk_id" → 追问"怎么验证引用是真的" ❌ |
| **异常处理** | "LLM 超时了怎么办？" | 现在会 500 ❌ |
| **测试** | "核心逻辑测试覆盖率多少？" | "有几个测试，但 6 个挂了" ❌ |
| **数据安全** | "客户数据怎么保证不外泄？" | 现在全发第三方 API，且客户数据在 git 里 ❌❌ |
| **成本** | "一次问答成本多少？" | 没统计过 ❌ |

**完成第 1 个月路线能解决 7 条**（部署部分、数据库、异常、测试、成本、数据安全、RAG 参数部分）。剩下的 Agent 与生成质量在第 2 个月。

### 8.4 如果我是面试官，会问这 12 个问题

**A 组：验证真实性（3-4 个）**

1. 你说 MRR@3 从 58.33% 提升到 65.00%，**样本是几道题？** 这个提升统计上显著吗？
2. RRF 权重 `bm25_weight=0.5, faiss_weight=1.0` 是**怎么确定的**？试过其他组合吗？
3. FAISS 取 k=5、BM25 取 k=10，**为什么不对称？** 这会不会压制向量检索的召回？
4. 你的 `source_file` 字段与代码里取的 `metadata['source']` **不一致，你知道吗？**（← 这题会直接暴露没跑过自己的测试）

**B 组：验证深度（4-5 个）**

5. 如果语料从 35 个 chunk 涨到 10 万个，**架构哪里会先崩？** 怎么改？
6. Query Rewrite 在 `failure_cases.md` 里记录了会**反向伤害**检索。什么情况下该跳过改写？怎么判断？
7. 合同审查一条规则解析失败，**整份合同作废**。如果客户一份 60 页合同跑到第 25 条失败，怎么办？
8. `rule_price = base_cost * max(max_ratio, 1.2)`。如果 COD 超标 100 倍但氨氮正常，**这个公式算出的价格客户会接受吗？** 怎么处理"算出来比市场价高"的情况？
9. `with_structured_output` 失败率大概多少？**怎么监控和重试？**

**C 组：验证工程与产品（3-4 个）**

10. 这个系统**怎么部署到客户内网**？本地 LLM 用什么？显存要多少？
11. 客户问"AI 会不会乱说"，**你拿什么证明不会**？
12. 如果客户说"这跟我买个 ChatGPT 知识库有啥区别"，**你怎么答**？

**这 12 题里，现在能答好的大概 4 题**（1、2 部分、5 部分、8 部分）。完成 3 个月路线后能答好 10 题以上。

### 8.5 还需要补充什么，才能证明独立交付能力？

**"独立交付"的证明物不是代码，是这 5 样：**

| 证明物 | 现状 | 补法 |
|---|---|---|
| **① 一条命令跑起来** | ❌ | `docker compose up` 或 README 5 分钟启动 |
| **② 一套评估数字** | ⚠️ | 50-100 题，含检索 + 生成 + 引用准确率，有 JSON 报告 |
| **③ 一份私有化证明** | ❌ | 断网跑通的截图/视频 + 本地 vs 云端对比表 |
| **④ 一份方案书** | ❌ | 10 页，含架构/评估/实施/风险/报价 |
| **⑤ 一段 demo 视频** | ❌ | 3 分钟，非技术人员能看懂价值 |

**特别是 ③ 和 ④ —— 这两样是"解决方案工程师"与"应用开发者"的分界线。会写代码的人多，能把技术包装成客户能买的方案的人少。**

### 8.6 如何把项目包装成有说服力的企业 AI 解决方案案例？

#### ❌ 不要这样包装（常见错误）

> "基于 LangChain + FAISS + RAG + Agent 的工业污水智能问答系统，实现了知识库问答、智能报价、合同审查三大模块。"

**问题**：全是技术名词，没有一个业务结果。面试官/客户听完不知道解决了什么问题。

#### ✅ 应该这样包装（STAR + 数字 + 取舍）

> **S（背景）**：外委污水处理业务中，报价依赖老员工经验（一份报价 2 小时），制度文件分散在 4 类文档，合同审查靠法务逐条看（一份 2 小时）。业务量增长后成为瓶颈。
>
> **T（任务）**：用 AI 把这三件事的耗时压到 10 分钟内，且结论必须可追溯到原文（业务方不接受"AI 说了算"）。
>
> **A（行动）**：
> 1. **检索层**：构建 BM25 + FAISS 混合检索。**手写 RRF 融合**，并设计固定 `rewritten_query` 的评估协议消除改写波动，MRR@3 从 58.33% → 65.00%。
> 2. **报价层**：把非标准化报价拆成"制度测算价（规则）+ 历史相似案例（检索）"两层，明确区分制度价与商务报价边界，避免 AI 越权定价。
> 3. **审查层**：规则驱动 + 结构化输出，三态判断（符合/问题/无法判断）+ 强制原文证据，**刻意保留"无法判断"以避免模型硬编**。
> 4. **取舍**：评估后**主动放弃** Reranker（先补 Hit@5 再定）、LangGraph（无分支流程）、MCP（单工具单客户端）、多 Agent（无协作需求）。
>
> **R（结果）**：报价耗时 2h → 10min；合同初审 2h → 5min（人工复核保留）；制度查询从"问人"变成"自助"；建立 50 题评估基线，每次改动有据可依。

**关键在 A.4 —— 讲"我没做什么"比讲"我做了什么"更能证明水平。**

#### 三个加分附件

1. **一页架构图**（用本报告 §2 那张，删掉标红部分）
2. **一页评估报告**（指标表 + 失败案例分析摘要，直接引用 `failure_cases.md`）
3. **一段 3 分钟 demo 视频**（输入水质 → 出报价 → 传合同 → 出报告）

**这三样东西的组合，比 3000 行代码有说服力。**

---

## 九、下一步最值得执行的五件事

### ① 修 P0 三连：引用来源、报价历史、`base_cost`

| 项 | 内容 |
|---|---|
| **为什么做** | 这三个 bug 让项目最核心的两个卖点（可追溯、历史案例参考）**在现场是坏的**。一次 demo 就会崩 |
| **解决什么问题** | `src/rag.py:13` 取 `metadata['source']`（实际是 `source_file`）→ 所有引用显示"未知来源"；`api.py:43` 传空 DataFrame → `/price` 历史案例恒为空；`api.py:46` `base_cost=10.0` vs 测试 `8.93` → 测试通过 ≠ 线上正确 |
| **预计投入** | **3 小时** |
| **难度** | ★☆☆☆☆（低） |
| **完成标准** | ① `/ask` 返回 `sources: [{chunk_id, file_id, source_file, section}]`，**不出现"未知来源"**<br>② `/price` 输入"COD 8000, 氨氮 500, 总磷 30"返回**非空** `historical_cases`（≥1 条）<br>③ `grep -r "8.93" --include="*.py"` 只出现在测试，且测试从配置文件读同一值 |

### ② 建立可运行环境：requirements + venv + 测试转绿

| 项 | 内容 |
|---|---|
| **为什么做** | **别人跑不起来你的项目，一切归零。** 这是求职与售前的入场券 |
| **解决什么问题** | 无依赖声明、两个解释器都缺包、6 个测试红、根目录 `test_pricing.py` 被 pytest 误收后报错 |
| **预计投入** | **1 天** |
| **难度** | ★★☆☆☆（低，但琐碎） |
| **完成标准** | ① `git clone` → `python -m venv .venv` → `pip install -r requirements.txt` → `pytest` **20/20 全绿**，零手工干预<br>② `ruff check .` 零 error<br>③ 删除全部注释代码（`main.py:55-104`、`evaluate.py:52-89,212-227`）<br>④ `test_pricing.py`、`main_test_pricing.py` 移到 `scripts/`<br>⑤ `src/__init__.py` 存在 |

### ③ 数据层：SQLite 五张表 + 统一报价数据源

| 项 | 内容 |
|---|---|
| **为什么做** | 这是"学习项目"到"产品"的分水岭，也是**最大的能力空白**（数据库 0/10） |
| **解决什么问题** | 两份冲突 Excel、客户数据在 git 里、审查记录不落库、对话不留痕、评估集长不大 |
| **预计投入** | **3-4 天** |
| **难度** | ★★★☆☆（中） |
| **完成标准** | ① 建 `customer / sample / quote / contract_review / qa_log` 五张表<br>② 迁移脚本把两份 Excel 合并入库（统一列名为 `COD_mg_L` 风格），**列名冲突有显式报错**<br>③ `api.py:43` 的空 DataFrame 换成 repository 查询<br>④ `git ls-files data/` 不含 `construct/`、`structured/`、`faiss_index/`<br>⑤ 能跑出：「某客户近 3 次送样的 COD 趋势 + 对应成交价」 |

### ④ 补日志与异常隔离

| 项 | 内容 |
|---|---|
| **为什么做** | 现在外部 LLM 抖一下就 500，且出问题无法定位。**这是稳定性第一杀手** |
| **解决什么问题** | 业务代码 0 处 try/except、0 处 logging、LLM 无超时、合同审查一条失败全崩 |
| **预计投入** | **2 天** |
| **难度** | ★★☆☆☆（低） |
| **完成标准** | ① `logging` 结构化输出（JSON），每次请求带 `request_id`，记录 `stage / model / latency_ms / tokens`<br>② LLM 调用统一 `timeout=60, max_retries=2`<br>③ 断网调 `/ask` → `503 {"error":"llm_unavailable","request_id":"..."}`，**无堆栈**<br>④ 合同审查：3 条规则中第 2 条人为抛异常 → 仍返回 3 条结果（含 1 条 `status="审查失败"`）<br>⑤ `/health` 与 `/ready` 可用 |

### ⑤ 评估集扩容到 50 题 + 补 Hit@5

| 项 | 内容 |
|---|---|
| **为什么做** | 现在的 70% 只覆盖 5/35 个 chunk，**没有决策价值**。且它挡住了两个关键决策（要不要 reranker、RRF 权重怎么调） |
| **解决什么问题** | 评估集 20 题 / 7 组答案 / 5 个 chunk；无 Hit@5 导致 reranker 决策无依据；BM25 用 `question`、FAISS 用 `rewritten_query` 口径不一致 |
| **预计投入** | **2 天**（主要是标注时间） |
| **难度** | ★★★☆☆（中，费时但不难） |
| **完成标准** | ① 50-100 题，**覆盖全部 35 个 chunk**（现在只覆盖 5 个）<br>② 每题含 `id / question / rewritten_query / relevant_chunk_ids / intent_category`<br>③ `scripts/eval_retrieval.py` 输出 JSON：Hit@3、**Hit@5**、MRR@3、Recall@10，按 intent 分类<br>④ **能给出明确结论**："Hit@5=85% 而 Hit@3=68% → Ranking 问题，reranker 值得上" 或 "Hit@5≈Hit@3=70% → Recall 问题，reranker 无用，该改 chunk"<br>⑤ BM25 与 FAISS 使用**同一套 query**（要么都用 rewritten，要么都报两组） |

---

## 十、技术负责人视角：接下来一个月

### 判断

> **一个月只做一件事 —— 把项目从"看起来完整"变成"真的能用"。**
>
> **不开任何新功能。不引入任何新技术。不写任何新模块。**

### 具体安排

**第 1 周：止血 + 可运行**
- 修 P0 三连（3 小时）
- requirements + venv + 测试转绿 + 删死代码（1 天）
- 客户数据移出 git，清洗历史（半天）
- 加 CI 最小版（半天）

**第 2 周：异常与日志**
- 全局 logging + `request_id`
- LLM 统一包装（超时/重试/领域异常）
- FastAPI `exception_handler`
- 合同审查单条容错
- 补 6 个核心测试（agent 循环、合同容错、pricing 列契约、引用校验）

**第 3 周：数据层**
- SQLite 五张表 + 迁移脚本
- 报价链路切 DB
- `qa_log` 开始记录真实问答

**第 4 周：评估可信化**
- 评估集 50 题，覆盖全部 chunk
- 补 Hit@5 + Recall@10
- 出第一份有统计意义的评估报告
- 用数据回答"要不要 reranker"

### 为什么优先做这四件，而不是别的？

**理由一：这四件的共同点是"解锁后续所有工作的可信度"。**

- 不修 P0 → 以后每次 demo 都要现场解释"这里显示未知来源是正常的"
- 不建环境 → 以后每次改进都无法验证（跑不了测试）
- 不建数据层 → 评估集永远长不大，系统永远不变好
- 不扩评估集 → 所有技术决策都是猜的

**这四件事有个共同性质：它们不做，别的事做了也没法证明有效。**

**理由二：这四件是"减法"，能立刻提升项目在他人眼中的质量。**

项目已经"看起来很多"（三模块、RAG+Agent、前后端）。问题是**每一个都经不起细看**。

一个 8 周做了三个半成品的人，和一个 8 周做透一个模块 + 打好底座的人，面试官会选后者。因为**后者证明了"能把事做完"，前者只证明了"能快速开始"**。

**理由三：这四件直接对应能力表里最弱的四项。**

Python 工程化 2/10、数据库 0/10、部署 0/10、Agent 3/10。

**先补最弱的，不是先发挥最强的。** RAG 已经 7/10，再往上加 reranker 只会从 7 到 7.5；数据库从 0 到 5，是所有后续工作的地基。

**理由四：一个月后能拿出的东西完全不同。**

现在介绍项目：

> "我做了个工业污水的 RAG 系统，有问答、报价、合同审查三个功能。"

一个月后能说：

> "我做了个工业污水 AI 助手。别人 clone 下来 5 分钟能跑，20 个测试全绿，有 CI。三个功能的结论全部可追溯到原文（引用是校验过的，不是模型自己写的）。报价走 SQLite，能查任意客户的历史趋势。检索有 50 题评估基线，我说的 70% Hit@3 是覆盖全部语料的，我能告诉你每个参数为什么这么定。所有外部 LLM 调用有超时和降级，断网会返回明确的错误而不是崩溃。"

**第二种说法的信息密度和可信度，是第一种的 10 倍。而它一个月就能做到。**

### 一个必须说清的提醒

**不要在第 1 个月里偷偷加功能。**

修 bug 时顺手加个功能、重构时顺手换个框架，结果一个月后什么都没稳定下来 —— 这是这个阶段最常见的失败模式。

**把"不加新功能"当成纪律执行。** 想加的功能全部记到 `BACKLOG.md`，一个月后再看。

---

## 十一、附录：审查方法与证据清单

### A. 审查范围

| 类别 | 文件 |
|---|---|
| 源码 | `src/*.py`（12 个）、`main.py`、`api.py`、`app.py`、`evaluate.py`、`main_test_pricing.py`、`test_pricing.py` |
| 测试 | `tests/*.py`（8 个） |
| 文档 | `README.md`（25 节，17.6 KB）、`docs/agent_v02_design.md`、`docs/failure_cases.md` |
| 数据 | `data/processed/*.json`（4 个）、`data/eval/*.json`（3 个）、`data/rules/*.json`（2 个）、`data/*/price_history.xlsx`（2 个） |
| Notebook | `notebooks/*.ipynb`（12 个，含 10 个 checkpoint） |
| 配置 | `.gitignore`、`configs/`（空）、`data/faiss_index/manifest.json` |
| Git | 全量 `git log`（26 次）、`git ls-files`（53 个）、分支（`main`、`backup/main-before-mac-merge-20261117`、`origin/work/contract-review`） |

**未读取**：`.env`（按执行约束跳过，仅确认其存在且未被 git 跟踪）。

### B. 实际执行的验证

| 验证项 | 命令/方法 | 结果 |
|---|---|---|
| 测试套件 | `pytest tests/ -q` | **6 failed, 14 passed**（25.07s） |
| 引用来源字段 | 构造 `Document(metadata={'chunk_id','source_file'})` 调 `build_context` | 输出 `来源：未知来源\|F010_C015` |
| 报价历史为空 | 调 `analyze_wastewater_price` 传空 DataFrame | `historical_cases: []` |
| 报价列名冲突 | 用 `data/structured/price_history.xlsx` 跑 | `historical_cases: []`（列名不匹配静默失败） |
| 分块长度分布 | 遍历 `data/processed/*.json` | min 38 / max 1142 / mean 306.0 / median 161.5 |
| chunk 重复 | `Counter(chunk_id)` | 36 → 35，`F002_C016` 重复 2 次 |
| metadata schema | 聚合所有 chunk 的键集合 | 4 套 schema，**无 `source` 键** |
| 索引 hash 有效性 | `is_index_valid()` | True（`b156f30c…`），但 hash 仅含 mtime |
| 评估集覆盖度 | 统计 `relevant_chunk_ids` | 20 题 / 7 组答案 / 仅 5 个 chunk |
| 依赖缺失 | 两个解释器 `pip list` + import | 均缺 `jieba`/`rank_bm25`/`pytest` 中的部分或全部 |
| 配置一致性 | `grep "8.93\|10.0"` | `api.py:46` = 10.0，测试 = 8.93 |
| 日志缺失 | `grep "import logging"` | **0 处** |
| 异常处理 | `grep "try:\|except "` | 仅 `app.py` 4 处，`src/` 0 处 |
| 敏感数据入库 | `git ls-files data/` | 含 2 份真实客户 `price_history.xlsx` |
| 语法兼容性 | `ast.parse(feature_version=(3,11))` | OK（`contract_review.py:83` 嵌套引号 f-string 在 3.12+ 才需注意，当前 3.11 也可解析） |
| Agent 可导入性 | `from src.agent import pricing_agent` | OK（但 `openai.resources.beta.threads` 是内部路径，有断裂风险） |

### C. 本次审查未做的事

- **未修改或删除任何源代码**
- **未读取 `.env`、API Key、密码**
- **未调用任何外部付费 API**（未执行 `rag_answer`、`pricing_agent`、`review_contract` 的真实链路）
- **未执行 `pip install` 到项目环境**（为运行测试，在系统 Python 安装了 `pytest`/`jieba`/`rank_bm25`，属审查环境准备，未写入项目依赖文件）
- **未上传任何项目数据到外部**

### D. 明确标注的不确定项

| 项 | 不确定原因 |
|---|---|
| RRF 权重 0.5/1.0 的实际效果 | 需重跑评估对比不同权重，本次未执行（避免 API 调用） |
| Hit@5 的真实数值 | 需运行 `evaluate.py`，涉及 embedding API 调用，本次未执行 |
| 分块参数（chunk size / overlap） | 生成逻辑在 notebook 中，未完整追溯 148 个 cell 的参数传递 |
| `docs/agent_v02_design.md` §3-8 是否有其他版本 | 当前文件这些章节为空，可能存在于未提交的草稿中 |
| `notebooks/review.ipynb`、`langgraph_lesson_01.ipynb` 的意图 | 均只有 2-4 个 cell，是学习草稿，无生产价值 |
| `data/reports/合同审查报告.docx` 的生成质量 | 37.8 KB，未逐条核对审查结论的准确性 |

---

## 十二、最后的真实评价

**不给鼓励，给三个判断。**

### 判断一：技术判断力明显高于技术水平，这是好事，也是陷阱

能判断"不该上 reranker"、"要固定 `rewritten_query` 才公平"，说明**思维质量**到位。但代码里 `documnts`、`matahash`、`retireval_doc`，和"业务代码 0 处异常处理"，说明**执行标准**没跟上。

**思维质量决定天花板，执行标准决定起点。** 天花板不低，但起点因执行标准低而被压得很低。补执行标准比提升思维快得多 —— 这就是为什么第 1 个月全是"无聊的工程活"。

### 判断二：最大的风险不是技术不够，而是"永远在学新东西，永远不做完一个"

8 周 26 次提交，从 RAG 到 Agent 到合同到 LangGraph 练习。这个节奏说明学习能力强，但也说明**在用"学新东西"来回避"把旧东西做透"**。

后者枯燥、没有新鲜感、看不到进度条，但它是从"学习者"到"工程师"的唯一路径。

### 判断三：这个项目真正的商业价值不在 RAG，在"懂工业污水业务"

RAG 技术栈，市场上一万个会写的人。但"知道一份工业污水合同该查哪 30 条"、"知道报价时算出来的 148 元/吨客户不会接受"、"知道危废判定要找安全环保部" —— **这些是稀缺的**。

所以差异化定位不是"AI 技术专家"，是**"懂工业污水业务的 AI 工程师"**。这个定位在售前场景极其值钱，因为售前最难的就是"既懂技术又懂客户业务"。

**顺着这个定位走：把合同规则库做到 30-50 条，把报价方法论做到能解释"为什么这个客户该给这个价"** —— 这两件事别人抄不走，而 LangChain 谁都会用。

---

*报告完*
