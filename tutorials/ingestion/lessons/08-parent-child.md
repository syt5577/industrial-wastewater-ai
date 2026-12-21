# 第 08 课 · 命中子块后补全父块上下文

## 企业问题与本课目标

询问青禾一号厂的教学水样超限后怎么办时，「结果超限时先复核采样记录」可能先被命中。这段里的「超限」指向上文的 `COD ≤ 120 mg/L`。**本课要通过子块的 `parent_id` 找回完整语境，并保留命中的 `chunk_id` 作为引用。** 厂名、限值与流程均为虚构。

前置知识是字典、列表和集合，能使用第 06 课的段落切分与第 07 课的表格行组。 [文字切片](06-chunking.md) · [表格切片](07-tables.md)

- **A级 · 理解、修改和调试**　能构造父子记录，按 ID 查找所属父块，并在补充上下文时保留子块引用。
- **B级 · 理解设计并能阅读和调用**　会按父块 ID 去重，能说明累计字符预算、命中顺序和缺失父块如何影响结果。
- **C级 · 了解即可**　知道项目会校验快照中的父子关联，也会用确定性摘要生成 ID。内容版本在下一课细讲。

## 跟着数据走

“超限如何复核”可能只命中操作段落，接收条件却在同一规程的上一段。示例将 [examples/lesson_08.py](../examples/lesson_08.py) 的 `PASSAGE` 交给 `make_parent_child()`，获得一个父块和两个子块。读第二个子块的 `metadata.parent_id`，用它查父块字典。终端会显示命中子块本身没有限值，通过父块可以找到限值。练习使用自测生成的 P01 等固定编号，便于手推预算。先用普通循环写出 `parents[parent_id] = record` 的索引过程，再读字典推导式。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_08`。

## 输入、字段与预期输出

`make_parent_child()` 接收业务身份 `D_QH01`、教学版本 `D_QH01@demo` 和 `source_file="青禾教学手册.md"`。正文就是下面两段，中间有一个空行。

```text
青禾一号厂教学接收规则
COD ≤ 120 mg/L，适用于常规接收。

结果超限时先复核采样记录，复核完成后按教学流程登记。
```

返回一个父块和两个子块，记录均含 `page_content` 与 `metadata`。父块正文为整段章节，第二个子块正文仅为超限处置句。第二个子块的完整形状如下。父块具有相同的 `doc_id`、`revision_id`、`parent_id`、`source_file`、`source_anchor` 和 `content_type`，子块另有 `chunk_id` 和 `paragraph_index`。

```json
{
  "page_content": "结果超限时先复核采样记录，复核完成后按教学流程登记。",
  "metadata": {
    "doc_id": "D_QH01",
    "revision_id": "D_QH01@demo",
    "parent_id": "P_8c7966818cc1b356b980d496",
    "source_file": "青禾教学手册.md",
    "source_anchor": "",
    "content_type": "text",
    "chunk_id": "C_d0830b37c682d575d3f1124b",
    "paragraph_index": 2
  }
}
```

独立练习直接接收已经命中的子块 `hits`，每块仍使用上述双层结构，读取 `metadata.chunk_id` 和 `metadata.parent_id`。`parents` 是从 `parent_id` 到完整父块字典的映射，每个父块的 `metadata` 携带对应 ID。用以下五个命中与三个父块练习，`max_parent_chars=7`。

| 命中顺序 | `chunk_id` | `parent_id` | 子块正文 | 查到的父块正文 |
| --- | --- | --- | --- | --- |
| 1 | C01 | P01 | 常规接收 | 限值与处置 |
| 2 | C02 | P01 | 超限复核 | 限值与处置 |
| 3 | C03 | P02 | 水样流程 | 水样流程说明 |
| 4 | C04 | P03 | 复核记录 | 复核 |
| 5 | C05 | P99 | 旧版记录 | 缺失 |

```json
{
  "child_ids": ["C01", "C02", "C03", "C04", "C05"],
  "parent_ids": ["P01", "P03"],
  "parent_texts": ["限值与处置", "复核"]
}
```

## 从最小实现到完整示例

1. 先给一个父块建索引。用命中子块的 `parent_id` 查正文，以该子块的 `chunk_id` 引用。

   ```python
   parents = {"P01": {"page_content": "限值与处置"}}
   hit = {"metadata": {"chunk_id": "C02", "parent_id": "P01"}}
   source = hit["metadata"]
   print(source["chunk_id"], parents[source["parent_id"]]["page_content"])
   ```

2. 运行完整示例。`make_parent_child()` 默认按空行分段，保留一份整章父块。它也接受 `child_texts`，这样第 07 课已切好的表格行组可以直接做子块。若原文有重复章节，可传入不同 `source_anchor` 区分位置。

   ```console
   python -m tutorials.ingestion.examples.lesson_08
   ```

   ```text
   父块：1，子块：2
   命中子块：结果超限时先复核采样记录，复核完成后按教学流程登记。
   命中子块本身包含限值：False
   按 parent_id 查到的父块包含限值：True
   ```

   从 `matched_child` 跟到 `parent_index`，确认打印的是查到的父块。回答中的引用仍是命中子块，不随上下文扩展而改写。 [示例源码](../examples/lesson_08.py)

## 独立练习

编辑 [exercises/lesson_08.py](../exercises/lesson_08.py) 的 `expand_context(hits, parents, max_parent_chars=...)`。自测传入两个命中同父块的子块、其他父块的命中及一个失联引用。输出字典分别记录子块编号、已补充的父块编号和父块正文。结果只补充一次共享父块，预算按已加入正文的字符数累计，原子块引用仍保留。

补全 `expand_context(hits, parents, *, max_parent_chars)`。沿命中顺序收集所有子块 ID，再考虑是否补充其父块。记录 `seen` 与累计 `used`。同一父块只加入一次，加入前检查 `used + len(text) <= max_parent_chars`。遇到父块重复、缺失或过长时继续查看下一条命中。最后返回前面列出的三个列表。 [练习模板](../exercises/lesson_08.py)

用表格手算一次。P01 有 5 字，加入后剩 2 字。下一条是同一父块，跳过。P02 有 6 字，超预算。P03 有 2 字，恰好可用完预算。P99 缺失，C05 仍保留。预算为 0 时仍返回所有子块引用，负预算抛出 `ValueError`。

## 测试与验收

| 测试组 | 检查结果 | 企业工程理由 |
| --- | --- | --- |
| 确定性与外键 | 重跑得到同样 ID，每个子块能用父块 ID 查到整章，空正文抛错。 | 索引结果需要回到同一次发布的来源。 |
| 顺序与去重 | 保留 C01 到 C05，P01 只加一次。 | 证据引用保持独立，共用上下文控制输入大小。 |
| 累计预算与缺失 | 预算 7 时跳过 P02 并加入 P03，缺失 P99 时保留 C05。 | 一条太长或无法加载的上下文不应遮住后续可用证据。 |

第一条用讲义中的输入检查学员补写的函数，完成后打印 `第 08 课练习通过`。第二条用同一组断言检查参考解答，并运行三个课的回归测试。 [本课测试](../tests/test_lessons_07_09.py)

```console
python -m tutorials.ingestion.exercises.lesson_08
python -m unittest tutorials.ingestion.tests.test_lessons_07_09 -v
```

参考程序以本课正文的两段为命中，打印 `保留子块引用：2，补充父块：1`。 [参考答案](../solutions/lesson_08.py)

## 综合任务

用第 07 课独立练习的主案例 `rows_per_chunk=1`、`keep_with_previous={3}` 产出两个表格块。将它们的 `page_content` 传给 `child_texts`，父块正文用 `render_table_chunk(SAMPLE_TABLE, 0, 3)["page_content"]`。为父块设置 `source_anchor="接收标准!A1:E5"`。只选第二个子块作为模拟命中，用它的 `parent_id` 找回整表。

打印 `子块数：2` 和 `补充标题：青禾一号厂来水限值（教学）`，断言第二个子块有第 4 行的「记录 | — | 归档 | — | 复核后」，父块还有完整 COD 限值行。再给同正文的副本设置另一处 `source_anchor`，确认它会产生不同的父块 ID。

## 常见错误与排查

- 子块查不到父块时，检查两个记录中的 `parent_id` 和用来建字典的键。
- 父块重复时，确认加入成功后更新 `seen`。预算不足时可继续处理下一条命中。
- 只输出父块 ID 时，核对引用契约。答案需要能追溯到真正命中的子块。
- 预算结果与项目不同，核对收费文本。练习只按父块正文的字符计数，正式上下文预算还算上补充来源前缀。

## 面试问题

1. 为什么检索粒度和生成时的参考上下文粒度可以不同？分别说明对召回与上下文预算的影响。
2. 两个高排名子块属于同一父块时，怎样同时保留两条证据并控制上下文大小？
3. 旧索引中的子块关联新快照中的父块失败，应按什么顺序检查索引版本、快照与外键？

## 正式项目对照

- 项目中的 `make_chunks()` 给章节、操作单元和表格行组生成父子记录，并保留原文坐标。发布前的 `validate_corpus()` 检查父子记录是否属于同一文档修订。 [chunking.py · make_chunks](../../../src/ingest/chunking.py#L281) · [validate.py · validate_corpus](../../../src/ingest/validate.py#L43)
- `load_ingestion_snapshot()` 读取同一快照的子块和父块文本，`build_context()` 保留子块引用，附加预算内的父块。正式逻辑按已渲染内容去重，练习按父块 ID 去重便于观察。 [loader.py · load_ingestion_snapshot](../../../src/loader.py#L137) · [rag.py · build_context](../../../src/rag.py#L10)
- 示例版本 `D_QH01@demo` 是教学占位值。下一课用原件字节摘要构造真正的 `revision_id`。 [第 09 课](09-identity.md)
