# 第 09 课 · 识别同一业务文档的内容修订

## 企业问题与本课目标

青禾一号厂的虚构教学手册被复制过，也有一次内容修订。管道需要保留原版本的引用，又要判断这次观察的是同一内容还是新版本。**本课要用稳定的 `doc_id` 和原件字节哈希判断文件状态。** 数值和操作说明均是合成数据。

前置知识是第 02 课的 `Path` 与文件读取，以及第 08 课的父子记录。本课只依赖 Python 标准库，示例和练习都使用临时目录。 [扫描与读取](02-scan.md) · [父子块](08-parent-child.md)

- **A级 · 理解、修改和调试**　会对字节流计算 SHA-256，能用 `doc_id` 和 `file_hash` 构成 `revision_id`。
- **B级 · 理解设计并能阅读和调用**　能解释改名、同字节副本、字节修订与业务身份更换分别影响哪些标识。
- **C级 · 了解即可**　知道文件哈希可参与后续增量判断，是否能复用产物还要检查处理参数和缓存状态。

## 跟着数据走

归档人员把一份污水规程改名时，知识库仍需辨别它是否为同一版；追加新的操作要求则需要留下新版。示例入口在临时目录创建初版、同字节副本和修订版。`hash_file(path)` 读取的是磁盘原始字节，`revision_id(doc_id, file_hash)` 将文档身份和摘要组合起来。终端会看到 64 位十六进制摘要长度和三个 `True`。读到 `while block := stream.read(...)` 时，可先把它展开为循环内读取、发现空字节就退出、否则更新摘要。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_09`。

## 输入、字段与预期输出

`file_hash` 是原件字节的 SHA-256 摘要，显示为 64 位十六进制字符。`doc_id` 是登记的业务身份。本教程把 `doc_id@file_hash` 作为 `revision_id`。当业务身份相同而文件内容改变时，新修订号能与旧修订号区分。

练习 `classify_file(path, doc_id, previous=None)` 返回 `(状态, 本次记录)`。`path` 指向一个文件。`previous` 是同一业务文档的上一条记录，含 `doc_id`、`file_hash` 和 `revision_id`，首次输入为 `None`。下面三份教学文件采用 UTF-8，无 BOM，`\n` 表示一个 LF 换行字节。

| 路径文件名 | UTF-8 正文 | `doc_id` | `previous` | 预期状态 |
| --- | --- | --- | --- | --- |
| 青禾教学说明.txt | `COD ≤ 120 mg/L\n` | D_QH01 | `None` | `new` |
| 同字节副本.txt | `COD ≤ 120 mg/L\n` | D_QH01 | 首次记录 | `unchanged` |
| 青禾教学说明修订版.txt | `COD ≤ 120 mg/L\n补充复核记录。\n` | D_QH01 | 首次记录 | `modified` |

首次调用的完整本次记录如下，状态为 `new`。第二次输出记录内容相同。第三次修订用新哈希 `80cd7177105f723305cdd881be934078e7df24de813c569b8585dfe0fe50b8b5` 生成新修订号，并继续使用 `D_QH01`。

```json
{
  "doc_id": "D_QH01",
  "file_hash": "bcdf625b7d16baeda1b80ceeed615e436843274fc21927000eadc65e6579047f",
  "revision_id": "D_QH01@bcdf625b7d16baeda1b80ceeed615e436843274fc21927000eadc65e6579047f"
}
```

若把同字节副本登记为另一份文档 `D_QH02`，它的哈希仍然相同，修订号会因身份字段而不同。给 `D_QH02` 的调用传入 `D_QH01` 的上次记录，应抛出 `ValueError`。

## 从最小实现到完整示例

1. 先用两段字节确认变化发生在原件字节。LF 与 CRLF 显示相似，字节不同，因此哈希也不同。

   ```python
   from hashlib import sha256

   one = sha256(b"demo\n").hexdigest()
   other = sha256(b"demo\r\n").hexdigest()
   print(len(one), one == other)  # 64 False
   ```

2. 写出文件版 `hash_file()`。用 `path.open("rb")` 读字节，每次读取 1 MiB 并调用 `digest.update(block)`，读到空字节串时结束。最后用 `hexdigest()` 得到摘要字符串。
3. 运行完整示例，观察已知同一业务文档的同字节副本与内容修订。示例会在临时目录写入原件、副本与修订版。独立练习使用前面表格中的三份文件。 [示例源码](../examples/lesson_09.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_09
   ```

   ```text
   哈希位数：64
   同字节换名，内容版本相同：True
   内容变更，内容版本改变：True
   新旧版本使用同一业务文档 ID：True
   ```

## 独立练习

编辑 [exercises/lesson_09.py](../exercises/lesson_09.py) 的 `classify_file(path, doc_id, previous=None)`。首次调用传入初版路径，返回 `("new", record)`；下一次将这条 `record` 传成 `previous`，同字节副本返回 `unchanged`，修订版返回 `modified`。改名误判时，分别打印两份字节摘要和传入的业务编号。

补全 `classify_file(path, doc_id, previous=None)`。先核对上次记录的业务身份，然后调用 `hash_file(path)`，构造包含三个字段的本次记录。按「无上次记录、哈希相同、哈希不同」返回 `new`、`unchanged`、`modified`。比较过程中保留原文件及上一条记录。上一条记录属于另一份业务文档时抛出 `ValueError`。 [练习模板](../exercises/lesson_09.py)

先按表格写出三个预期状态，再改一份文件并比较 `revision_id` 的 `@` 前后两部分。加上「同一哈希、不同 `doc_id`」的反例，观察版本与文档身份不会被误合并。

## 测试与验收

| 测试组 | 检查结果 | 企业工程理由 |
| --- | --- | --- |
| 流式摘要 | 计算大于一个缓冲块的合成文件，摘要与一次性对相同字节计算一致。 | 大文件和小文件都用原始字节作为版本依据。 |
| 三种状态 | 分别得到 `new`、`unchanged`、`modified`，修订后旧记录与旧原件可留存。 | 支持后续重跑决策及历史证据回查。 |
| 业务身份隔离 | 同字节、不同文档可有相同哈希和不同修订号；不同业务文档之间拒绝比较前代记录。 | 同内容可出现在不同来源和授权范围，身份归属需要保留。 |

第一条用三种状态和身份冲突检查学员补写的函数，完成后打印 `第 09 课练习通过`。第二条用同一组断言检查参考解答，并运行三个课的回归测试。 [本课测试](../tests/test_lessons_07_09.py)

```console
python -m tutorials.ingestion.exercises.lesson_09
python -m unittest tutorials.ingestion.tests.test_lessons_07_09 -v
```

参考程序可运行 `python -m tutorials.ingestion.solutions.lesson_09`，预期输出 `new unchanged modified`。 [参考答案](../solutions/lesson_09.py)

## 综合任务

把第 08 课的 `PASSAGE` 存成 UTF-8 临时原件，以真实字节摘要替换 `D_QH01@demo`。先从原版构造父子块，再将 `"\n\n复核后保留登记记录。"` 追加到一份修订副本，构造第二组父子块。两次调用保持 `doc_id="D_QH01"`。输出两份记录的 `doc_id`、`revision_id` 和 `parent_id`，再打印三个检查结果。

```text
两版 doc_id 一致：True
两版 revision_id 不同：True
两版 parent_id 不同：True
```

读回两份临时文件，断言各自的哈希仍对应输出的修订号。

## 常见错误与排查

- 仅改名就产生新修订号时，检查摘要输入是否包含路径、文件名或修改时间。
- 编辑器显示内容相同但摘要不同时，比较实际字节，尤其是 LF、CRLF、BOM 与 Office 内部属性。
- 更改内容后 `doc_id` 也变化时，检查是否错误地用文件哈希充当业务身份。
- `unchanged` 的文件仍被重新处理时，检查处理配置和元数据。这个状态只说明原件字节相同。

## 面试问题

1. 相同的文件哈希为什么还不足以合并两份业务文档？用不同来源或权限举例。
2. 文件字节未变，什么配置变化仍会导致重解析、重切片或重建索引？
3. 若只保留旧哈希，原件覆盖后怎么解释历史引用缺少哪些证据？

## 正式项目对照

- 项目中的 `hash_file()` 流式计算原件摘要。`discover()` 根据来源路径、显式业务登记、盘点哈希和歧义规则确认归属，`normalize_source()` 生成 `revision_id`。教学版传入已经确认的 `doc_id`。 [inventory.py · hash_file](../../../src/ingest/inventory.py#L53) · [inventory.py · discover](../../../src/ingest/inventory.py#L298) · [normalize.py · normalize_source](../../../src/ingest/normalize.py#L33)
- `_processing_key()` 将来源摘要与元数据、解析器、OCR、切片配置共同纳入处理指纹。可选原件归档与历史快照支持复查旧版本。下一课从本课的内容哈希出发判断处理产物是否可复用。 [pipeline.py · _processing_key](../../../src/ingest/pipeline.py#L71) · [publish.py · archive_original](../../../src/ingest/publish.py#L129) · [第 10 课](10-incremental.md)
