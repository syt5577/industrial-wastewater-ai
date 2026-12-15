# 第 14 课 · 用同一份子块驱动混合检索

## 企业问题

值班人员可能直接搜 `COD`，也可能问“怎么判断能否接收”。关键词适合命中指标名称和编号，向量检索可以为换一种说法的查询提供候选。两路结果应引用同一个版本的子块，特别是青禾一号厂虚构标准中的 `COD ≤ 120 mg/L`，引用时需要保留比较符、数值和单位。

## 前置与掌握层次

前置知识是第 8、13 课。先从快照找到 `page_content`、`metadata.chunk_id`、`metadata.parent_id` 和 `metadata.source_file`。

- **必须独立掌握**：说清 BM25 分数、FAISS 距离和 RRF 名次的区别，用子块 ID 融合并回查证据。
- **能够理解和修改**：分别构建两路排序，使用本地测试向量验证与正式检索函数的衔接。
- **仅需了解**：不同向量索引的性能调参和线上模型评估，需要合适的业务标注与规模数据。

## 技术原理

同一批子块作为两路索引的输入。实际项目对关键词使用 Jieba 分词和 BM25。BM25 结合词频饱和、逆文档频率和文档长度来衡量词项匹配。向量检索先对文档和查询分别编码，再由 FAISS 对向量做近邻查询。当前正式构建调用 `FAISS.from_documents` 的默认 L2 距离策略，越小表示距离越近。

RRF 按每个候选在各路中的名次累加 `weight / (k + rank)`，`rank` 从 1 开始。没有出现在一路的候选不从该路得分。项目使用 `k=60`，BM25 与 FAISS 的默认权重分别为 `0.5` 和 `1.0`。以下输入的第一名是 B。

| 结果列表 | 第一名 | 第二名 |
| --- | --- | --- |
| 关键词路 | A | B |
| 向量路 | B | C |

B 同时得到 `0.5 / 62` 与 `1.0 / 61`。C 得到 `1.0 / 62`，A 得到 `0.5 / 61`。融合只读取候选顺序，因此无需把 BM25 分数与 FAISS 距离换算到同一尺度。

## 最小示例

从仓库根目录运行。标准库示例用词项重合和相邻双字符重合生成两份排序，再应用 RRF。两路都是小型教学排序，输出用于观察候选和证据。可复用第 13 章保留的教学目录。

```bash
python -m tutorials.ingestion.examples.lesson_14
python -m tutorials.ingestion.examples.lesson_14 --root tutorials/ingestion/.work/lesson_13 --query COD
```

若已安装 `jieba`、`rank-bm25`、`langchain-core`、`langchain-community` 和 `faiss-cpu`，可执行正式函数复用示例。它把同样的教学子块转换成 LangChain `Document`，以固定词特征生成少量本地向量，然后调用项目的 BM25、FAISS 和 RRF 函数。测试向量只验证函数衔接，语义效果需要独立的检索评估。

```bash
python -m tutorials.ingestion.examples.lesson_14 --formal-local
```

[完整示例](../examples/lesson_14.py)

## 输入、输出及执行结果

`search_current(root, query, limit=3)` 输入教学快照根目录与查询。在一次调用中校验当前版本并检索子块，返回按分数排序的 `{"record": 子块, "score": RRF分数}` 列表。用标准库示例执行 `COD`，得到下面的证据。

```text
DEMO-001-C2 0.024590 青禾一号厂 COD ≤ 120 mg/L。
```

正式函数复用示例返回项目的 `{"document": Document, "score": RRF分数}` 结构。默认测试语料的首条命中同为 `DEMO-001-C2`，后续还有其他候选。词项重合路径只保留有重合的结果，项目路径直接取得各路 Top-K 候选。因此两次输出总条数可以不同。

## 分步骤练习

1. 写出上例 B 的两项分数，分别改动一路权重和一个候选的名次，先预测结果再调用 `rrf_rank`。
2. 为 `top_evidence` 调用 `search_current` 并把 `limit` 设为 1。若没有命中返回 `None`。若命中，返回 `source_file | chunk_id | page_content`。
3. 先发布含 `150 mg/L` 的旧版，再发布含 `120 mg/L` 的新版。查询 `COD` 并检查当前证据与旧快照清单的差异。

[练习骨架](../exercises/lesson_14.py) · [参考解答](../solutions/lesson_14.py)

## 独立任务

给另一座虚构厂补一条同名 `COD` 指标，使用独立的 `doc_id`、`chunk_id` 和父块。用“青禾一号厂 COD”和“另一厂 COD”分别查询，记录同名指标的排名、证据出处与预期厂区。解释正式应用为什么需要用厂区元数据限制候选，并给出一条跨厂误召回的回归用例。

## 常见错误与排查

| 现象 | 检查项 |
| --- | --- |
| 向量路的明显近邻排靠后 | 核对该配置的分值是距离还是相似度。默认正式 FAISS 路已经给出从近到远的候选。 |
| 融分后出现同一 ID 两次 | 检查两路 ID 是否一致，同时验证输入快照不存在重复子块。 |
| 当前答案引用旧标准 | 确认两路来自同一 `CURRENT` 版本，检查运行进程是否仍使用原索引。 |
| 标准库有结果而正式本地复用示例结果不同 | 对照分词、固定测试向量和 Top-K 的行为。用固定问题和人工标注证据比较检索质量。 |

## 验收

- 查询 `COD` 的第一条证据能定位到 `DEMO-001-C2`，正文保留 `≤ 120 mg/L`。
- RRF 练习的 B 得分等于 `0.5/62 + 1.0/61`，可说明为何分值与原始检索分数无关。
- 无命中时引用格式函数返回 `None`，切换当前版本后能查到新版证据。
- 可选依赖齐全时，本地测试向量能通过真实 BM25、FAISS 和 RRF 调用链。

```bash
python -m unittest tutorials.ingestion.tests.test_lessons_13_14.RetrievalTests
```

## 正式项目文件、函数与设计

- `build_bm25`、`bm25_search` 复用 Jieba 与 BM25，`build_faiss`、`faiss_search` 复用 LangChain FAISS 接口。`rrf_fusion` 用 `metadata.chunk_id` 合并两路候选，保留结果关联的原文和元数据。[src/retrieval.py](../../../src/retrieval.py) · [src/fusion.py](../../../src/fusion.py)
- `load_retrieval_resources` 在配置 `RAG_INGEST_ROOT` 时使用发布的子块，依次执行授权、清单与当前快照检查。默认 Embedding 是 SiliconFlow 上的 `BAAI/bge-m3`。本章可选演示只调用检索函数和本地测试向量，省去正式服务初始化。[main.py](../../../main.py) · [src/loader.py](../../../src/loader.py)
- `load_or_build_snapshot_index` 依据子块文件摘要、Embedding 配置和索引模式确定缓存身份。新的快照索引缓存使用本地原生 FAISS 文件及其校验清单，文档映射从已验证的子块重建。此处在内存构建小型测试索引。[src/indexing.py](../../../src/indexing.py)
- `rag_answer` 串接查询改写、两路检索、RRF 和答案生成。`build_context` 提供来源和子块编号，可在启用 `RAG_PARENT_CONTEXT=1` 时补充通过校验的完整父块。外部调用还要求 `RAG_ALLOW_EXTERNAL_API=1` 及每份文档的外部模型授权。可用 `evaluate.py --eval-data` 指定与当前子块 ID 对应的标注集。[src/rag.py](../../../src/rag.py) · [evaluate.py](../../../evaluate.py)

## 面试题

1. BM25 给出高分，FAISS 给出小距离，RRF 为什么可融合这两路？请用 A、B、C 的例子说明。
2. 两路都使用同一个子块 ID 有哪些用途？切片策略变化后如何验证标注集的 ID 仍能对应当前证据？
3. 测试向量与正式 Embedding 能分别验证哪些问题？如果将正式模型更换成另一版本，为什么需要检查索引缓存？
