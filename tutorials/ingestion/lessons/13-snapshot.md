# 第 13 课 · 把同一批记录发布为可回查的快照

## 企业问题与本课目标

青禾一号厂的虚构接收标准从 `COD ≤ 150 mg/L` 更新到 `COD ≤ 120 mg/L`。索引器如果在更新途中读到新子块和旧父块，就可能引用过期的上下文。本课目标是**把同一批已校验的记录作为一个快照发布，并能分别读到当前证据和历史证据**。

前置知识是 JSONL、父子块的关联、SHA-256 和批次校验。第 12 课的 `prepare_release()` 用 `title` 和 `text` 演示编排与错误传播。毕业项目在批次准备和校验结束后，才将下面三组记录交给本课的发布函数。 [第 12 课](12-pipeline.md) · [毕业项目](../capstone.md)

- **A级 · 理解、修改和调试**　用快照编号和 `CURRENT` 查回指定代次，能判断发布中断时读者会看到哪一代。
- **B级 · 理解设计并能阅读和调用**　能描述序列化、文件摘要、清单、目录提交与指针切换之间的关系。
- **C级 · 了解即可**　单机以外的并发发布和故障恢复需要结合存储系统设计。

## 跟着数据走

当接收限值更新时，查询方应一次读到同一代规程的正文和来源，旧版也要可回查。[examples/lesson_13.py](../examples/lesson_13.py) 的 `demo_rows(1)` 和 `demo_rows(2)` 各返回三张表。先把 `*demo_rows(1)` 读成普通写法 `documents, parents, children = demo_rows(1)`，再把这三项依次传给 `publish_snapshot(root, documents, parents, children)`。发布生成三份 JSONL、清单和 `CURRENT`。默认命令将它们写在临时目录，输出旧版 150、新版 120，以及相同输入复用快照的 `True`。若要给第 14 课使用同一个快照，按下文的 `--root` 命令保留目录。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_13`。

## 输入、字段与预期输出

`publish_snapshot(root, documents, parents, children)` 接受一个教学输出目录和三组已通过业务校验的字典列表。本例的新版每组恰有一行。

`documents.jsonl` 记录来源文件与业务身份。

```json
{"metadata":{"doc_id":"DEMO-001","plant":"青禾一号厂","source_file":"青禾一号厂-水质接收标准.txt","version":"v2"}}
```

`parent_chunks.jsonl` 保存能提供完整上下文的段落。

```json
{"metadata":{"doc_id":"DEMO-001","parent_id":"DEMO-001-P2","plant":"青禾一号厂","source_file":"青禾一号厂-水质接收标准.txt","version":"v2"},"page_content":"青禾一号厂水质接收标准\nCOD ≤ 120 mg/L。超限时联系值班工程师。"}
```

`child_chunks.jsonl` 保存可检索的精确证据。这里的 `parent_id` 指向上一行，`chunk_id` 用于引用具体命中。

```json
{"metadata":{"chunk_id":"DEMO-001-C2","doc_id":"DEMO-001","parent_id":"DEMO-001-P2","plant":"青禾一号厂","section":"水质接收标准","source_file":"青禾一号厂-水质接收标准.txt","version":"v2"},"page_content":"青禾一号厂 COD ≤ 120 mg/L。"}
```

`manifest.json` 将三个原始字节摘要、行数和模式版本绑定在同一个代次。对应的清单如下。

```json
{
  "schema_version": 1,
  "snapshot_id": "f6440b15ed4cf24bc830ddbc1304c71bf4858052d3ffb565ab65437f342ffdad",
  "files": {
    "documents.jsonl": {"sha256": "5b43fa37d320a6d5e14d4b8b8df0e3b7ef337593d3282fd9746e6429ffef27d2", "records": 1},
    "parent_chunks.jsonl": {"sha256": "0317707b2796df3ac99c1f4916a94f9439663a84f67540e21fff75227452c5c0", "records": 1},
    "child_chunks.jsonl": {"sha256": "0a5208f0a243ca0f0aa251f57e9a93513f983468eb450a8cca092e43c56041c1", "records": 1}
  }
}
```

`snapshot_id` 是发布函数的返回值，也是写入 `CURRENT` 的 ASCII 字符串。文件末尾还有一个换行。这个生成关系可以帮助区分以下编号。

| 字段 | 表达的信息 | 示例 |
| --- | --- | --- |
| `doc_id` | 逻辑文档的业务身份 | 旧版和新版都是 `DEMO-001` |
| `version` | 业务人员记录的版次 | `v1`、`v2` |
| `file_hash` | 正式管道记录的原始文件字节摘要 | 同一业务版次的文件字节仍可能变化 |
| `snapshot_id` | 已发布语料及清单模式的摘要 | 上面清单中的 64 个十六进制字符 |
| `run_id` | 正式管道的一次运行 | 语料可以复用旧快照，同时记录一次新运行 |

`read_snapshot(root, snapshot_id=None)` 返回四个键。它们是固定的 `snapshot_id` 及 `documents`、`parents`、`children` 三个记录列表。省略编号时从 `CURRENT` 选一代。练习使用历史编号 `ac8e50176e4d5126ed39cee8f17ff4ba417e0934f17afc150501c3aa978c8d06` 和上面的当前编号，预期输出以下结果。

```json
{
  "previous_id": "ac8e50176e4d5126ed39cee8f17ff4ba417e0934f17afc150501c3aa978c8d06",
  "current_id": "f6440b15ed4cf24bc830ddbc1304c71bf4858052d3ffb565ab65437f342ffdad",
  "previous_text": "青禾一号厂 COD ≤ 150 mg/L。",
  "current_text": "青禾一号厂 COD ≤ 120 mg/L。"
}
```

## 从最小实现到完整示例

1. **先把一条记录写成可核对的字节。** 固定键顺序、分隔符和 UTF-8。末尾换行属于产物字节的一部分。如果编辑器转换换行，或输入列表的行顺序变化，即使字段值保持不变，文件摘要也会变化。

   ```python
   import hashlib
   import json

   record = {"metadata": {"doc_id": "DEMO-001", "version": "v2"}}
   line = json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
   payload = (line + "\n").encode("utf-8")
   print(hashlib.sha256(payload).hexdigest())
   ```

2. **先提交数据，再切换指针。** 示例把三份文件写进同一根目录下的临时目录，计算摘要与行数，再计算清单的 `snapshot_id`。`ready.rename(target)` 把完整代次交给 `snapshots/<snapshot_id>/`。`os.replace(pointer, current)` 原子替换同一文件系统上的 `CURRENT`，这是读者开始选择新代次的地方。已存在的同号快照经过校验后可以复用。临时目录中的文件都已关闭，写入时刷新的文件内容与断电时目录项的持久性是两个层面的保证。

3. **固定编号后读取。** `read_snapshot()` 读取一次指针，校验编号和清单，然后验证三份文件的摘要与行数才返回。快照编号可以检查内容是否一致，目录访问权限负责控制谁能改动产物。

4. **运行完整示例。** 第一个命令使用临时目录，第二个命令保留结果供第 14 课读取。`CURRENT` 只会在对应代次的四个文件齐备后更新。 [示例源码](../examples/lesson_13.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_13
   python -m tutorials.ingestion.examples.lesson_13 --root tutorials/ingestion/.work/lesson_13
   ```

   ```text
   旧版证据 青禾一号厂 COD ≤ 150 mg/L。
   当前证据 青禾一号厂 COD ≤ 120 mg/L。
   相同输入复用快照 True
   ```

## 独立练习

编辑 [exercises/lesson_13.py](../exercises/lesson_13.py) 的 `compare_first_child(root, previous_id)`。自测先发两版并给你第一版编号。分别用明确的旧编号和默认的当前指针读取，返回两个编号与两段正文。当前版为空时其首条正文应为 `None`。若旧版和当前版返回同一句，检查是否两次都省略了编号。

完成 `compare_first_child(root, previous_id)`。输入为已有两份快照的目录和历史编号。用 `read_snapshot()` 取出指定历史快照，再读取当前快照。从各自的 `children` 列表取第一条 `page_content`。返回前面示例中的四个键。任一版本的子块列表为空时，该版本的证据文本字段为 `None`。历史编号无效时，原样传递读取触发的 `ValueError`。 [练习模板](../exercises/lesson_13.py)

## 测试与验收

| 测试组 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 对比两代 | 完整比较两个 ID 和两条正文。再发布空快照，历史仍有正文，当前正文为 `None`。 | 历史引用仍要保留，当前缺失证据需要单独表示。 |
| 校验清单 | 改动当前子块的一个数值，读取时报出文件校验错误。形如 `../outside` 的历史编号也被拒绝。 | 防止未经验证的文件成为检索输入。 |
| 指针更新失败与重试 | 模拟 `os.replace` 失败，确认旧版仍可读。解除模拟后重跑，确认新读取指向已安装的代次。 | 写入中断后可以恢复，同时保存最后一次完整发布。 |
| 单次读取同一代 | 第一次读到 `CURRENT` 后立即制造切换，核对本次返回的父块和子块仍来自最先读到的代次。 | 避免同一次检索建立在混合版本上。 |

第一条命令运行自己的练习。模板初始会抛出 `NotImplementedError`，完成后打印 `第 13 课练习通过`。第二条命令用同一组练习断言校验参考实现，还检查发布和读取边界。 [本课测试](../tests/test_lessons_13_14.py)

```console
python -m tutorials.ingestion.exercises.lesson_13
python -m unittest tutorials.ingestion.tests.test_lessons_13_14.SnapshotTests -v
```

解决后再查看参考答案。 [参考答案](../solutions/lesson_13.py)

## 综合任务

先为 `demo_rows(2)` 创建一个快照。在练习稿中仅修改新版子块的 `metadata.section`，例如改为 `水质接收标准 / 进水样`，保持 `doc_id` 与 `version` 相同。再次发布并记录两个快照编号、两份清单中变化的文件摘要，以及旧版和新版的章节值。再用第 14 课命令查询你保留的输出目录，核对命中的证据来自哪一代。 [第 14 课](14-retrieval.md)

## 常见错误与排查

- 同样的业务数据产生了不同 ID 时，核对记录的行顺序、文本编码和换行符。
- 环境报告文件被占用时，检查是否已经关闭临时指针文件以及是否有别的进程在发布。
- 明明有两个快照却总取出新版时，检查历史查询是否把旧编号传给了 `read_snapshot()`。
- 路径校验失败时，从教学目录的 `CURRENT` 读出 ASCII 编号，核对相同目录名和清单编号。

## 面试问题

1. 为什么一次无变化的重跑可能得到相同的 `snapshot_id` 和新的 `run_id`？
2. 写完新目录后进程退出，重启前读者会看到哪一版？指出可见性实际切换的位置。
3. 原始文件与业务版次都相同，哪些检索产物的变化仍会改变快照编号？

## 正式项目对照

- `canonical_json()`、`digest()` 和 `publish_snapshot()` 定义正式快照。正式实现逐行写入并累积摘要，每份文件写完后刷新。运行入口用 `writer_lock()` 串行化同一根目录的发布。Windows 某些短暂的 `PermissionError` 由 `_install()` 做有限重试。 [publish.py · publish_snapshot](../../../src/ingest/publish.py#L150) · [publish.py · writer_lock](../../../src/ingest/publish.py#L38)
- `run()` 和 `_process_run()` 管理批次校验、发布和运行报告。`SERVING_BLOCKED` 用于文档撤回、到期或外部模型授权变化时暂停提供存在问题的快照。 [pipeline.py · _process_run](../../../src/ingest/pipeline.py#L196) · [pipeline.py · run](../../../src/ingest/pipeline.py#L255)
- `load_ingestion_snapshot()` 加载正式语料。线上资源还会通过 `SnapshotDocuments.assert_current()` 检查指针变化及截止日期。本课读取器用于分析教学快照和历史证据。 [loader.py · load_ingestion_snapshot](../../../src/loader.py#L137) · [loader.py · SnapshotDocuments](../../../src/loader.py#L63)
