# 第 11 课 · 把入库失败表示成可定位的问题

## 企业问题与本课目标

虚构的青禾一号厂上传新版规程。一段文字只剩空格，另一段却指向旧版父块。如果程序直接发布，检索即使命中，也可能拿不到足够的正确上下文。本课的目标是**在发布前检查记录与关联，并用稳定的问题结构报告失败**。

先读第 08 课的父子关系和第 10 课的缓存流程。需要知道字典、集合及 `try/except` 的基本行为。本课只用标准库。

- **A级 · 理解、修改和调试**　能检查空白、重复 ID、父子关联，并为预期的读取失败生成问题记录。
- **B级 · 理解设计并能阅读和调用**　能区分校验结果与面向排查的日志，明白为什么要检查版本。
- **C级 · 了解即可**　知道正式项目在发布前还检查来源坐标、审批与有效期。

## 跟着数据走

污水知识库要将坏编码、空白原件或父子断链留给复核，避免问题记录进入发布。示例调用 [examples/lesson_11.py](../examples/lesson_11.py) 的 `demo_corpus("   ")` 生成文档、父块和带空白正文的子块。三个列表交给 `validate()`，问题字典中的 `code`、`entity_id` 交给 `log_issues()`。终端会看到 `ERROR EMPTY_CHUNK C1` 和 `发布检查：阻止发布`。练习演练更上游的单文件读取，用实际临时文件区分失败原因。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_11`。

## 输入、字段与预期输出

`validate(documents, parents, children)` 接受三个列表。下面是一份完整的演练语料。教学中的厂区、规则与数值均为虚构。

```python
documents = [{"metadata": {"doc_id": "DEMO-01", "revision_id": "DEMO-01-v1"}}]
parents = [{
    "metadata": {"doc_id": "DEMO-01", "revision_id": "DEMO-01-v1", "parent_id": "P1"},
    "page_content": "青禾一号厂示例规程",
}]
children = [{
    "metadata": {"doc_id": "DEMO-01", "revision_id": "DEMO-01-v1", "parent_id": "P1", "chunk_id": "C1"},
    "page_content": "   ",
}]
```

每类 ID 在所属集合里必须唯一。父块和子块都要有非空正文，并与文档使用相同的 `doc_id` 和 `revision_id`。子块另通过 `parent_id` 关联同一文档版本的父块。示例中只有子块为空，输出为以下问题列表。

```python
[{"code": "EMPTY_CHUNK", "entity_id": "C1", "severity": "error"}]
```

`code` 是可断言的错误码，`entity_id` 是文档或块的业务标识，`severity` 是严重级别。本课只产生 `"error"`。没有问题时返回 `[]`，供后续编排正常推进。

独立练习 `read_for_ingestion(path, doc_id)` 接收合成原件的 `Path` 和业务 ID，返回 `(正文或 None, 问题列表)`。正常输入保留解码后的正文空白。通过 `Path.read_text(encoding="utf-8")` 读取时，系统的不同换行符统一成 `\n`。以下各例使用 `doc_id="DEMO-01"`，问题包含 `entity_id="DEMO-01"` 和 `severity="error"`。

| 原件输入 | 返回正文 | 问题码 |
| --- | --- | --- |
| 不存在，或者无法打开 | `None` | `READ_FAILED` |
| `b"\xff"` | `None` | `READ_FAILED` |
| `b" \n\t"` | `None` | `EMPTY_SOURCE` |
| UTF-8 文本 `"  青禾一号厂 COD ≤ 120 mg/L。\n"` | 保留边界空白的解码文本 | 无，返回 `[]` |

## 从最小实现到完整示例

1. **先检查一条正文。** 对比空字符串和只含空格的字符串。通过 `strip()` 判断，保留原记录供后续追踪。

   ```python
   record = {"metadata": {"chunk_id": "C1"}, "page_content": "   "}
   if not record["page_content"].strip():
       print("EMPTY_CHUNK", record["metadata"]["chunk_id"])  # EMPTY_CHUNK C1
   ```

2. **再查关联。** 逐一用文档、父块、子块的 ID 建索引，赋值前查重复。按 `parent_id` 找到记录后，再比较父块的 `(doc_id, revision_id)` 是否和子块一致。把上方父块的版本改为 `DEMO-01-v2`，关注 `DOCUMENT_LINK` 和 `PARENT_LINK`。
3. **让结果与日志各有用处。** 先获取问题列表，再把错误码和业务 ID 交给 `log_issues()`。示例将日志送到标准错误流，把发布检查结论送到标准输出。捕获两个输出流可分别观察，自动化测试可直接断言返回列表。 [示例源码](../examples/lesson_11.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_11
   ```

   ```text
   ERROR EMPTY_CHUNK C1
   发布检查：阻止发布
   ```

4. **在文件边界处理读取失败。** 用临时目录中的不存在路径测试 `OSError`，再用字节 `b"\xff"` 做 UTF-8 解码反例。只捕获可预期的读取与解码错误，方便定位程序其他位置的缺陷。

## 独立练习

编辑 [exercises/lesson_11.py](../exercises/lesson_11.py) 的 `read_for_ingestion(path, doc_id)`。自测依次传入缺失路径、坏 UTF-8、空白文本和正常文本。返回二元组的第一项是正文或 `None`，第二项是问题列表。坏编码应能从 `READ_FAILED` 定位到对应文档，只有空白应归为 `EMPTY_SOURCE`。

补全 `read_for_ingestion(path, doc_id)`。严格使用 UTF-8，保留成功正文，只用去掉边界空白的副本判断正文是否为空。每个失败返回 `None` 和一条问题，错误码按前面的输入表决定。保持原件只读，让调用方选择何时写日志。 [练习模板](../exercises/lesson_11.py)

## 测试与验收

| 测试组 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 单条记录 | 空块与重复 ID 分开验证，检查错误码和业务 ID。 | 避免空证据进入索引，避免同 ID 的产物被覆盖。 |
| 跨记录关联 | 验证正确链路、父块缺失、父块跨版本。 | 分辨能命中与能回到正确版本的区别。 |
| 文件读取 | 用完整元组比较四类输入，并核对原件字节。 | 原件可复核，失败原因可供后续重跑。 |
| 日志 | 捕获一条 `code entity_id` 错误日志。 | 便于运维定位，同时减少正文暴露。 |

第一条命令测试自己的读取实现。模板未补全会报 `NotImplementedError`，完成后输出 `第 11 课练习通过`。第二条命令复用同一组测试验收参考实现，再测关联与日志。 [本课测试](../tests/test_lessons_10_11.py)

```console
python -m tutorials.ingestion.exercises.lesson_11
python -m unittest tutorials.ingestion.tests.test_lessons_10_11.QualityTests -v
```

完成后再查看参考答案。执行 `python -m tutorials.ingestion.solutions.lesson_11` 会输出 `READ_FAILED` 和相应的结果元组。 [参考答案](../solutions/lesson_11.py)

## 综合任务

先将空白子块替换为一条有效正文，复制语料做两个反例。一份把 `parents` 改为空列表；另一份保留 `P1`，将父块 `metadata.revision_id` 改为 `DEMO-01-v2`。两个结果都应包含 `PARENT_LINK`，旧版父块还会产生 `DOCUMENT_LINK`，失去可用关联的文档或父块可能再报告空关联。把结果传给 `log_issues()`，确认两批都无法发布。思考一份文档通过读取检查后，哪些错误仍需要全批次校验才能发现。

## 常见错误与排查

- 全是空格的正文通过时，在判定表达式中检查 `strip()`。
- 重复记录悄悄消失时，确认在给字典键赋值前检测冲突。
- 关联只核对了 ID 时，再核对父块和文档的 `revision_id`。
- 日志出现正文或整个路径时，回看传给日志函数的字段。

## 面试问题

1. 为什么读取阶段和发布阶段都要检查？各举一个只有该阶段能发现的错误。
2. 用户删除旧版规程，语料库仍引用其子块时，最先有哪些可观测现象？
3. 运维日志应怎样定位一个失败块？怎样保留信息又避免带出原文？

## 正式项目对照

- `Issue` 保存错误码、消息、严重级别与可选位置。`validate_corpus()` 检查文档元数据、审批、来源、父子版本和空文档。正式代码对完全相同的重复行告警并折叠，对冲突 ID 报错。教学版把两类重复都作错误处理。 [models.py](../../../src/ingest/models.py#L5) · [validate.py](../../../src/ingest/validate.py#L25)
- `_process()` 检查空原件、解析产物和处理期间的源字节变化。`_process_run()` 再检查整个候选语料，`run()` 为非预检运行保存 `processing_report.json`。处理状态和报告、发布使用判断分别对应编排中的阶段。 [pipeline.py](../../../src/ingest/pipeline.py#L91) · [报告与发布](../../../src/ingest/pipeline.py#L221)
- 教学毕业项目的 `build()` 在缓存前和整批发布前调用本课的 `validate()`。它在文件循环额外记录异常发生阶段与来源。下一课将这一顺序放进小型的批次编排。 [capstone.py](../capstone.py#L106) · [第 12 课](12-pipeline.md)
