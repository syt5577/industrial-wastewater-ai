# 第 14 课 · 用混合排序找到可回查的证据

## 企业问题与本课目标

值班人员可能直接搜 `COD`，也可能询问“指标超限要做什么”。接收标准与处置步骤都可能成为候选。本课目标是**从同一份已发布的子块中融合两路候选排序，返回能按子块编号回查的证据**。青禾一号厂及限值均为虚构。

前置知识是父子块、字典字段访问，以及第 13 课的 `read_snapshot()`。用标准库完成本课即可，也可以在装好检索依赖后运行离线集成示例。 [第 08 课](08-parent-child.md) · [第 13 课](13-snapshot.md)

- **A级 · 理解、修改和调试**　能从子块 ID 找回来源和正文，能用两路名次计算 RRF 分数。
- **B级 · 理解设计并能阅读和调用**　能区分关键词得分、向量距离和融合得分，解释两路为什么要使用同一批子块。
- **C级 · 了解即可**　知道正式 Embedding 效果要用业务问题和人工标注验证，索引性能还取决于语料规模。

## 跟着数据走

值班员问 COD 时，需要把匹配证据与具体规程关联起来。默认入口调用 [examples/lesson_14.py](../examples/lesson_14.py) 的 `publish_demo(root)`，将第 13 课提供的样例行与附加证据写入临时快照，随后用默认查询 `COD` 调用 `search_current()`。函数读取当前代次的 `children`，生成两路教学候选，交给 `rrf_rank()` 再按子块 ID 取回证据。终端输出 `DEMO-001-C2 0.024590 青禾一号厂 COD ≤ 120 mg/L。`。传入 `--root` 时，输入改为该目录已发布的快照。可选正式函数模式的调用方式见下文。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_14`。

## 输入、字段与预期输出

`search_current(root, query, limit=3)` 接收第 13 课的教学快照根目录、查询字符串和返回条数上限。独立练习调用它取第一条命中，查询是 `COD`。示例默认发布以下三个子块。三条的 `doc_id` 与 `version` 均为 `DEMO-001` 和 `v2`，`source_file` 均为 `青禾一号厂-水质接收标准.txt`。

| `chunk_id` | `parent_id` | `page_content` |
| --- | --- | --- |
| DEMO-001-C2 | DEMO-001-P2 | 青禾一号厂 COD ≤ 120 mg/L。 |
| DEMO-001-ACTION | DEMO-001-P2 | 超限时联系值班工程师。 |
| DEMO-001-SAMPLE | DEMO-001-P-SAMPLE | 采样时记录时间。 |

标准库路径返回字典列表。`record` 是完整子块，`score` 是融合得分。对默认快照查询 `COD`，完整结果如下。

```json
[
  {
    "record": {
      "page_content": "青禾一号厂 COD ≤ 120 mg/L。",
      "metadata": {
        "doc_id": "DEMO-001",
        "version": "v2",
        "plant": "青禾一号厂",
        "source_file": "青禾一号厂-水质接收标准.txt",
        "parent_id": "DEMO-001-P2",
        "chunk_id": "DEMO-001-C2",
        "section": "水质接收标准"
      }
    },
    "score": 0.02459016393442623
  }
]
```

练习需要把第一条命中的来源、子块 ID、正文合为完整引用，并保留正文中的比较符、数值和单位。

```text
青禾一号厂-水质接收标准.txt | DEMO-001-C2 | 青禾一号厂 COD ≤ 120 mg/L。
```

查询没有命中时，教学检索函数返回空列表，引用练习返回 `None`。可选的正式函数复用路径返回 `{"document": Document, "score": 分数}` 的列表，字段通过 `result["document"].metadata` 和 `result["document"].page_content` 读取。

## 从最小实现到完整示例

1. **先用同一份子块生成两路候选。** 示例在一次已验证的读取中取得全部子块，以相同的 `chunk_id` 跟踪每个候选。标准库路径按词项集合重合与相邻双字符集合重合给出两份小排名。下面换成查询 `COD 超限`，两路第一名不同。

   | 检索路 | 查询特征 | 超限处置子块的重合数 | COD 子块的重合数 | 名次顺序 |
   | --- | --- | --- | --- | --- |
   | 词项重合 | `cod`、`超`、`限` | 2 | 1 | ACTION → C2 |
   | 双字符重合 | `co`、`od`、`d超`、`超限` | 1 | 2 | C2 → ACTION |

   采样子块在两路都没有重合。这里的中文单字和双字符用于透明演算。正式关键词路使用 Jieba 分词和 BM25，得分受词频、逆文档频率和文档长度影响。正式向量路先对文本编码，再让 FAISS 根据向量距离返回近邻。

2. **用名次计算融合得分。** 每路从名次 1 开始，按 `weight / (k + rank)` 累加。缺席的路线没有该项贡献。教学例使用与项目相同的默认权重 `(0.5, 1.0)` 和 `k=60`。因此 C2 得 `0.5/62 + 1.0/61`，ACTION 得 `0.5/61 + 1.0/62`。C2 的融合分数更高。

   ```python
   from tutorials.ingestion.examples.lesson_14 import rrf_rank

   words = ["DEMO-001-ACTION", "DEMO-001-C2"]
   bigrams = ["DEMO-001-C2", "DEMO-001-ACTION"]
   print(rrf_rank([words, bigrams], (0.5, 1.0))[0][0])  # DEMO-001-C2
   ```

3. **从 ID 回到证据。** `search_current()` 根据融合排名，从该代快照的子块字典取回完整记录。第 13 课已有输出目录时可以直接查询它。第一条命令使用本课的三个子块，第二条使用上一课保留的产物。 [示例源码](../examples/lesson_14.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_14 --query "COD 超限"
   python -m tutorials.ingestion.examples.lesson_14 --root tutorials/ingestion/.work/lesson_13 --query COD
   ```

   第一条命令输出两条证据。

   ```text
   DEMO-001-C2 0.024458 青禾一号厂 COD ≤ 120 mg/L。
   DEMO-001-ACTION 0.024326 超限时联系值班工程师。
   ```

4. **可选运行正式检索函数。** 已安装 `jieba`、`rank-bm25`、`langchain-core`、`langchain-community` 和 `faiss-cpu` 时，示例将子块转换为 `Document`，用四个词特征生成测试向量，再实际调用项目的 BM25、FAISS 和 RRF 函数。例如，`COD` 的测试向量为 `[1.0, 0.0, 0.0, 0.0]`，四维依次对应 `cod`、`超限`、`采样`、`工程师`。这个步骤用确定性数据验证接口衔接，正式模型的语义效果需要另一组评估数据。默认输入 `COD` 的第一条仍是 C2。正式路径直接取得各路的 Top-K 候选，返回结果可能多于标准库路径。

   ```console
   python -m tutorials.ingestion.examples.lesson_14 --formal-local
   ```

## 独立练习

编辑 [exercises/lesson_14.py](../exercises/lesson_14.py) 的 `top_evidence(root, query)`。自测先发布教学样例。以 `COD` 查询时，取首条教学命中的 `record`，从其 `metadata` 读文件名和子块 ID，再带上 `page_content`。预期为 `青禾一号厂-水质接收标准.txt | DEMO-001-C2 | 青禾一号厂 COD ≤ 120 mg/L。`，查询 `warranty` 应返回 `None`。

完成 `top_evidence(root, query)`。输入为快照根目录和查询。调用 `search_current()` 并取 `limit=1`。有命中时，从首条结果的 `record` 取 `metadata.source_file`、`metadata.chunk_id` 和 `page_content`，用 ` | ` 拼接，返回完整字符串。没有命中时返回 `None`。本课用能命中 `COD` 的记录和无命中的 `warranty` 查询检查两个分支。 [练习模板](../exercises/lesson_14.py)

## 测试与验收

| 测试组 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 融合名次 | 对 `COD 超限` 核对两条命中的顺序，并校验 C2 得分等于 `0.5/62 + 1.0/61`。 | 可以区分召回来源和融合权重造成的排序变化。 |
| 完整引用与无命中 | 比对来源、ID 和正文全字符串，用 `warranty` 核对返回 `None`。 | 证据需要能够回查，缺失证据需要明确表示。 |
| 当前版与重复 ID | 发布新版后核对正文出现 `≤ 120 mg/L`。构造重复子块编号时检查错误。 | 旧索引与重复身份都会影响证据定位。 |
| 可选正式函数 | 用本地测试向量验证实际 BM25、FAISS 与 RRF 的第一条命中。 | 在接入外部模型前先确定索引与候选的数据接口。 |

第一条命令运行你的练习。模板初始会抛出 `NotImplementedError`，完成后打印 `第 14 课练习通过`。第二条命令用相同的引用用例检查参考实现，同时验证排序和版本边界。缺少可选检索依赖时，正式函数的集成用例会显示为跳过。 [本课测试](../tests/test_lessons_13_14.py)

```console
python -m tutorials.ingestion.exercises.lesson_14
python -m unittest tutorials.ingestion.tests.test_lessons_13_14.RetrievalTests -v
```

完成后再查看参考答案。 [参考答案](../solutions/lesson_14.py)

## 综合任务

从本课快照取出原文和厂区字段，为另一个虚构厂区构造一份有相同指标名的新文档，给它独立的 `doc_id`、`parent_id` 与 `chunk_id`。发布后分别查询两个厂区的 COD。检查每条命中的 `metadata.plant` 与引用范围，写出一个能发现跨厂误召回的测试。在毕业项目的合成原件中，再做一次数值变更和重跑，核对保留的旧快照、当前命中及源文件位置。 [毕业项目](../capstone.md)

## 常见错误与排查

- 读取命中时出现 `KeyError`，先确认模式。标准库读 `hit["record"]`，正式函数复用示例读 `hit["document"]`。
- 判断向量结果好坏时，先看分数的定义。项目默认 FAISS 索引使用 L2 距离策略，距离小的候选更近。
- 同一来源文本重复出现时，检查是否为不同 ID 重复切片，或是否在构建两路候选时重复添加了同一 ID。
- 新旧标准混用时，核对两路索引是否基于同一个快照，检查运行进程是否已重新加载资源。

## 面试问题

1. BM25 给出高分，FAISS 给出小距离，RRF 如何统一使用它们的排序信息？
2. 一个子块既命中关键词又命中向量时，哪一个字段保证它们合并成同一条证据？
3. 采用新 Embedding 模型后，为什么需要检查缓存身份并重新验证检索效果？

## 正式项目对照

- `build_bm25()`、`bm25_search()` 复用 Jieba 与 BM25。`build_faiss()`、`faiss_search()` 负责 LangChain FAISS 构建与查询。`rrf_fusion()` 使用 `metadata.chunk_id` 汇合两路结果。可选示例直接调用这些函数。 [retrieval.py · build_bm25](../../../src/retrieval.py#L5) · [retrieval.py · build_faiss](../../../src/retrieval.py#L38) · [fusion.py · rrf_fusion](../../../src/fusion.py#L1)
- 配置 `RAG_INGEST_ROOT` 时，`load_retrieval_resources()` 加载并核对正式快照。该模式调用外部模型时，需要进程授权 `RAG_ALLOW_EXTERNAL_API=1` 和每份文档的 `external_api_approved`。正式使用 SiliconFlow 的 `BAAI/bge-m3`，本课本地测试向量用于验证函数契约。 [main.py · load_retrieval_resources](../../../main.py#L42) · [loader.py · load_ingestion_snapshot](../../../src/loader.py#L137)
- `load_or_build_snapshot_index()` 用子块文件摘要、Embedding 配置和索引模式计算缓存身份。缓存保存原生 FAISS 文件及校验清单，加载时从已验证的子块重建文档映射。 [indexing.py · load_or_build_snapshot_index](../../../src/indexing.py#L115)
- `rag_answer()` 把查询改写、两路索引、RRF 和答案生成串起来。`build_context()` 保存来源及命中子块编号，可按配置补充已校验的完整父块。`evaluate.py --eval-data` 接受与当前语料匹配的人工标注。 [rag.py · build_context](../../../src/rag.py#L10) · [rag.py · rag_answer](../../../src/rag.py#L51) · [评估入口](../../../evaluate.py#L164)
