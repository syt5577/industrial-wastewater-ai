# 从零搭建工业污水文档入库管道

你已经跑过 RAG。本教程从检索之前的一步出发：怎么把一份规程变成一条可信、可重跑、能回到原文的检索记录。我们先用字典和少量函数拆开问题，再把各课产物连成一条可运行的管道。课程中的“青禾一号厂”、限值和操作流程均为虚构，只用于编程练习。

正式项目对照锁定在 `codex/rag-data-ingestion` 的提交 `725263a`。从第 1 课开始，读完每课再回看正式实现。可查阅全项目入口和原版教学审查。 [项目导读](project-map.md) · [14 课衔接审查](teaching-review.md) · [本轮可读性复查](reading-guide-review.md)

## 学习路线

| 课 | 主题 | 前置课 | A 级目标 |
| --- | --- | --- | --- |
| 01 | [Document 与 Metadata](lessons/01-document.md) | Python 字典、JSON | 构造带来源与有效期的文档，并判定适用范围 |
| 02 | [扫描、路径与读取](lessons/02-scan.md) | 01 | 稳定发现候选文件，区分读取结果与问题 |
| 03 | [TXT、Word、PDF、Excel 解析](lessons/03-formats.md) | 02 | 为四种格式保留原文位置，将表头与单元格对齐 |
| 04 | [Parser Dispatcher](lessons/04-dispatcher.md) | 03 | 增加格式入口并保持统一结构 |
| 05 | [Normalization](lessons/05-normalization.md) | 01、04 | 统一文本与元数据，保护业务值 |
| 06 | [基本与结构化切片](lessons/06-chunking.md) | 05 | 调试基本切片并比较三种边界 |
| 07 | [表格保护与切片](lessons/07-tables.md) | 03、06 | 让表格行组带着表头、单位和注记进入检索 |
| 08 | [父子文档](lessons/08-parent-child.md) | 06、07 | 通过子块补全共享父块且保留原引用 |
| 09 | [SHA-256、身份与版本](lessons/09-identity.md) | 02、08 | 区分文档 ID、文件哈希和内容版本 |
| 10 | [缓存与增量处理](lessons/10-incremental.md) | 05、09 | 定义何时命中、何时失效 |
| 11 | [校验、异常和日志](lessons/11-quality.md) | 08、10 | 用结构化问题记录拒绝错误数据 |
| 12 | [模块化编排](lessons/12-pipeline.md) | 02、04–11 | 按步骤准备完整批次并拦截阶段失败 |
| 13 | [Snapshot 发布](lessons/13-snapshot.md) | 09–12 | 选择一代完整语料并回看历史版本 |
| 14 | [对接 BM25、FAISS、RRF](lessons/14-retrieval.md) | 08、13 | 融合两路排名并核对命中的证据 |

主要依赖顺序是 **记录 → 扫描和解析 → 清洗和切片 → 身份与质量 → 编排和发布 → 检索**。第 7、8 课先拿到可追溯的块，第 9–11 课再讨论重跑与质量。等到第 13 课才引入发布指针，便于区分“转出了几份结果”和“用户究竟读到了哪一代结果”。

### 掌握等级怎么用

- **A级 · 必须理解、能够修改和调试**。能运行示例、定位输入与输出，并通过练习和断言验证局部修改。
- **B级 · 理解设计原理，能够阅读和调用**。能解释函数契约与取舍，并选择合适的调用参数。
- **C级 · 了解即可**。能够定位 OCR、FAISS 索引优化和跨机器发布等机制，掌握到阅读概念的程度。

路线表只列每课的 A 级目标。打开讲义可看到本课的 B、C 级内容。

### 每课练习顺序

1. 先读业务问题和契约，写下自己预期的输出和失败表现。
2. 打开每课的「跟着数据走」，按命令运行示例，对照实际数据手推一轮，再修改一个参数观察输出。
3. 在 `exercises/` 完成当课任务，用讲义里的练习命令检查自己的实现。通过后可用 `solutions/` 对照另一个实现思路。
4. 做当课综合任务。改一个输入或约束，加一条断言，解释结果为什么变化。最后阅读正式项目对照。
5. 记录运行命令、一个反例和你的判断理由。 [学习进度检查清单](progress.md)

## 运行方式

在仓库根目录使用 Python 3.11 或更高版本。基础课、纯文本管道和关键词教学检索用标准库即可执行，安装完成后的格式示例和可选检索示例也可离线运行。示例、练习、参考答案分别在 `examples/`、`exercises/`、`solutions/`。文件名统一采用 `lesson_01.py` 到 `lesson_14.py`。

```console
python -m tutorials.ingestion.examples.lesson_01
python -m tutorials.ingestion.exercises.lesson_01
python -m tutorials.ingestion.solutions.lesson_01
python -m unittest discover -s tutorials/ingestion/tests -v
```

运行 `exercises.lesson_01` 时，未完成的模板会明确报 `NotImplementedError`。补完后，练习命令直接检查你的实现。仓库的 `unittest` 使用相同的练习判定检查参考实现，同时验证示例和集成边界。测试使用合成数据与临时目录，缺失可选依赖时会标明跳过原因。

处理 DOCX、PDF 和 XLSX 时，使用正式项目已经列出的解析依赖。只做纯文本路线，可以跳过依赖安装。

```console
python -m pip install -r requirements-ingestion.txt
```

第 14 课还提供复用正式检索函数的离线示例。安装说明在该课，向量由本地确定性函数生成，可观察 BM25、FAISS、RRF 的接口与行为。这个实验的检索成绩不能视为 BGE-M3 的业务效果。

## 毕业项目

完成第 12–14 课后，按 [毕业项目说明](capstone.md) 从扫描、解析和切片跑到可查询的快照。连续运行两次，再改动一份**合成**原件，核对缓存命中、版本保留和检索出处。最终验收也包括一份失败文件及一次断链测试。
