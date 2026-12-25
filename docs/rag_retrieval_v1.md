# RAG 检索 V1 使用指南

这一版把 `notebooks/02_retrieval_evaluation.ipynb` 中验证的候选召回、元数据增强和精排接到 `/ask` 与 `/agent`。Notebook 中 10 份文档、703 个子块和 50 道正向题的指标是历史实验结果。当前可重复验证的是工程行为，实际效果应使用同一语料和评估集重新测量。

## 从问题到原始证据

以“这个客户的进水限值按哪一版协议？”为例，通过以下阶段时数据会发生这些变化。

1. **召回**。默认用原问题。BM25 把问题和语料分词，给出关键词排名。FAISS 把问题转成 BAAI/bge-m3 向量，在已构建的索引里查近邻。两路各取最多 50 个。
2. **融合**。按 `chunk_id` 把同一证据合并，分别按 `1 / (60 + 排名)` 累加。默认取 50 个。原 BM25 分值、FAISS 距离和两路排名保留，便于判断一条证据如何进入结果。
3. **精排**。给候选临时增加文档名、类型、厂区和章节，再交给硅基流动的 BAAI/bge-reranker-v2-m3。服务返回候选下标，项目据此取回最多 5 个原始文档。增强文本不写入索引和快照。
4. **组装及回答**。原始子块连同版本、来源和位置进入提示词。涉及具体合同的回答需要核对适用客户和版本。制度与合同有差异时，提示词要求分别说明来源及范围。证据不足时回答无法确认。`RAG_PARENT_CONTEXT=1` 可选择加入受长度预算约束的父块，默认只用子块。
5. **回查**。接口仍返回 `answer`，同时返回 `sources`，其中含 `chunk_id`、`parent_id`、原始 `page_content` 和快照提供的定位字段。在 `child_chunks.jsonl` 查相同 `chunk_id`，再按 `source_spans` 定位原始段落、表格行或页码。

`rrf_k` 控制排名衰减，`fusion_top_k` 控制融合输出条数。`bm25_score` 越高通常越相关，`faiss_score` 是默认 L2 距离，越小越近。精排成功后 `score` 为 `rerank_score`，`rrf_score` 单独保留。

## Windows 和 macOS 配置

在仓库根目录准备 Python 3.11 或 3.12。以下命令假设现有入库产物在 `data/ingestion`，以及本机已有业务服务所需的报价和合同配置。

Windows PowerShell

```powershell
git fetch origin
git switch --track origin/codex/rag-retrieval-v1
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
Copy-Item config/retrieval.example.toml config/retrieval.local.toml
$env:RAG_RETRIEVAL_CONFIG = "config/retrieval.local.toml"
$env:RAG_INGEST_ROOT = (Resolve-Path data/ingestion).Path
$env:RAG_INDEX_ROOT = "C:\rag-cache\wastewater"
```

macOS

```bash
git fetch origin
git switch --track origin/codex/rag-retrieval-v1
python3.11 -m venv .venv
source .venv/bin/activate
cp config/retrieval.example.toml config/retrieval.local.toml
export RAG_RETRIEVAL_CONFIG=config/retrieval.local.toml
export RAG_INGEST_ROOT="$PWD/data/ingestion"
export RAG_INDEX_ROOT="$HOME/rag-cache/wastewater"
```

首次切换可用上面的 `--track`。已有本地分支时使用 `git switch codex/rag-retrieval-v1`。两平台在激活环境后可运行相同命令。

```bash
python -m pip install -r requirements-ingestion.txt
python -m pip install langchain-community langchain-openai jieba rank-bm25 faiss-cpu python-dotenv httpx fastapi uvicorn python-multipart pandas
```

在本地 `.env` 设置 `SILICONFLOW_API_KEY`。完整 FastAPI 应用的合同审查沿用 `HUOSHAN_API`。确认当前语料中的文档均已获准把内容发给配置的供应商后，才在本地设置 `RAG_ALLOW_EXTERNAL_API=1`。RAG 入口检查此开关及文档的 `approval_status` 和 `external_api_approved`。同样的检查也适用于旧版 JSON 语料。对旧语料先核对来源审批，正式使用建议走入库发布。

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

在 Windows PowerShell 中发送调试请求

```powershell
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/ask" -ContentType "application/json" -Body '{"question":"What document specifies acceptance limits?","debug":true}'
```

在 macOS 中发送同一请求

```bash
curl http://127.0.0.1:8000/ask -H 'Content-Type: application/json' -d '{"question":"进水接收限值在哪份资料？","debug":true}'
```

普通调用可省略 `debug`。业务路由使用 `/agent` 的 `business_type="rag"`，把 `question` 和可选的 `debug` 放在 `payload` 中。调试结果只适合受控本地或内部服务，其中可能包含问题和业务来源。

## 配置、快照和对照实验

- `config/retrieval.example.toml` 包含可调参数。关闭 `rerank_enabled` 可查看纯 RRF Top5，关闭 `metadata_enrichment_enabled` 可查看纯正文精排。改写默认关闭，打开 `query_rewrite_enabled` 可以对比召回差异。改写只影响两路召回，重排仍用原始问题。调整参数后重启服务。
- 把 `RAG_INGEST_ROOT` 指向有 `CURRENT` 的输出根目录。正式服务只读取 `CURRENT`。想跑 `CURRENT_PARTIAL` 或按 ID 指定快照时，使用评估 CLI。外发实验还会核对该根目录的最新 `registry.json`，确认同一文件版本仍有效且有外发许可。
- 索引键包含快照有序子块文件的摘要及 Embedding 选项。相同的有效索引会直接读取，文件的校验和、向量数和文档顺序用于验证映射。改 RRF 参数、重排参数或增强开关无需重新生成向量。Embedding 模型或子块内容变化时重新构建。首次使用建议在 Windows 配置有写权限的英文路径 `RAG_INDEX_ROOT`。原生索引用 Python 文件流读写。
- 默认遇到超时、重试耗尽、异常响应或服务失败时回到 RRF Top5。调试结果给出 `rerank_status` 和 `degradation_reason`。设 `rerank_failure_policy = "error"` 可要求服务直接失败。权限错误继续阻断。远端 401、403 不重试。

## 批量评估与续跑

用当前快照真实的子块编号填写本地评估集。下面的编号是合成示例，占位编号需要替换。可以从 `child_chunks.jsonl` 复制 `metadata.doc_id` 和 `metadata.chunk_id`。

```json
[
  {"id":"Q01","category":"接收","query":"接收要求在哪份资料？","expected_doc_ids":["DEMO"],"relevant_chunk_ids":["DEMO-C1"],"expected_answer":"见示例条款","answerable":true},
  {"id":"Q02","category":"无答案","query":"资料未收录的问题","expected_doc_ids":[],"relevant_chunk_ids":[],"answerable":false}
]
```

```bash
python evaluate.py --eval-data data/eval/local.json
python evaluate.py --eval-data data/eval/local.json --snapshot CURRENT_PARTIAL
python evaluate.py --eval-data data/eval/local.json --mode bm25
python evaluate.py --eval-data data/eval/local.json --mode rrf --mode enriched_rerank
```

也可把 `--snapshot CURRENT_PARTIAL` 换成完整快照 ID。单独评估 BM25 且关闭改写时无需模型调用。默认五路对比分别测 BM25、FAISS、RRF、纯正文精排和增强精排，精排模式会显式启用所选变体。纯 BM25、FAISS 和 RRF 路径不运行重排。

输出默认在 `data/retrieval_eval/`，也可以指定 `--output-dir`。Notebook 直接读取 `retrieval_evaluation.json` 的 `details` 和 `summary`。成功的召回和重排按语料、查询及相关配置缓存；原命令再跑即可复用成功项并重试失败或降级项。耗时汇总使用原始测量，`cache_hits` 标识哪些结果来自缓存。变更模型配置后会分开计算相应阶段。需要重新测当次延迟时使用新的输出目录。

`failures.json` 收录失败、无效标注和未命中案例，`degraded.json` 单列回退。标注不存在时该题不计分。无答案题独立计数，系统仍可返回候选，检索评估不会把它当成生成已正确拒答。正向题优先计算子块指标，只有文档标注时按文档命中计分，明细的 `label_unit` 给出口径。Precision@5 分母固定为 5。CSV 可由 Notebook 展开 JSON 后导出。

## 排查模块

| 现象 | 从哪里看 |
| --- | --- |
| 召回不相关 | `retrieval.py`。先看 BM25 和 FAISS 的候选数量，再跑对应的 `--mode` 看正确证据是否进入候选。 |
| 两路有证据，融合排序偏低 | `fusion.py`。查 `bm25_rank`、`faiss_rank`、`rrf_rank`，并确认 `fusion_top_k`。 |
| 重排异常或回退 | `reranking.py`。查可选 `debug` 的重排数量、状态、原因和耗时。服务不记录完整请求正文。 |
| 检索正确，答案缺少依据 | `rag.py`。检查 `sources` 与生成阶段耗时，对照原始证据及合同版本。 |
| 使用了错误语料或索引 | `loader.py`、`indexing.py`。核对快照指针、审批和索引目录。 |
| 查改写 | `query_processing.py`。改写只在配置显式启用时运行。 |
| 查配置和入口 | `retrieval_config.py`、`main.py`、`api.py`。配置在 TOML，正式入口用同一检索链路。 |
| 查评估结果 | `evaluate.py` 是命令入口，`evaluation.py` 计算指标，`retrieval_evaluation.py` 管理五路结果和缓存。 |

本地回归可运行 `python -m pytest --import-mode=importlib -q`。测试用合成文档、内存 Embedding 和模拟 HTTP 响应。使用真实业务语料跑评估前，先核对语料版本和外发审批。
