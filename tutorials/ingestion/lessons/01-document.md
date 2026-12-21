# 第 01 课 · 用元数据表达文档的适用范围

## 企业问题与本课目标

两份规程都写着「COD ≤ 120 mg/L」，可能适用于不同厂区，或分属于新旧版。业务系统需要先确定哪些文件可以作为本次查询的证据。本课目标是**设计一条明确的文档记录，让代码能根据厂区和日期判断它是否适用**。青禾一号厂及全部限值均为虚构。

前置知识是字符串、字典、列表和函数。本课只用标准库。

- **A级 · 理解、修改和调试**　会构造 `page_content` 与 `metadata`，会从元数据判断适用性。
- **B级 · 理解设计并能阅读和调用**　能解释为什么 JSON 中用日期字符串存储、在 Python 中用 `date` 比较，以及 `None` 对不同日期字段表示什么。
- **C级 · 了解即可**　知道正式记录还会携带修订号与原文位置，第 02、08、09 课会逐步增加这些信息。

## 跟着数据走

如果两个污水厂采用不同的接收规程，检索出的限值需要先核对厂区和有效日期。此处的记录都由 [示例文件](../examples/lesson_01.py) 中的 `demo_documents()` 在内存生成。它将每组编号、厂区、起止日期交给 `make_document()`，后者返回两层字典。示例取第三条 `DEMO-001`，将固定查询日传给 `parse_calendar_date()`，再调用 `is_effective()`。终端先打印该条完整 JSON，再打印 `查询日处于有效期：True`。批量筛选使用同一批完整记录。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_01`。

## 输入、字段与预期输出

先看一份完整的构造输入。下面是传给 `make_document()` 的字段，`text` 在输出里命名为 `page_content`，`title` 在元数据中命名为 `document_title`。

| 构造输入 | 示例值 | 含义 |
| --- | --- | --- |
| `text` | `演示数据，不能用于业务决策。COD ≤ 120 mg/L。` | 可检索、可引用的证据正文 |
| `doc_id` | `DEMO-001` | 一份业务文档的标识 |
| `title` | `模拟进水限值` | 读者看得懂的标题 |
| `source_file` | `DEMO-001.txt` | 可供回查的文件名 |
| `plant` | `青禾一号厂` | 适用厂区，待确认时为 `None` |
| `effective_date` | `2026-01-02` | 从这天起生效，待确认时为 `None` |
| `expiry_date` | `2026-01-02` | 最后一个有效日，没有已知截止日时为 `None` |

完整输出如下。每次构造都包含三个可空字段，序列化后 `None` 变成 JSON 的 `null`。文本中的比较符和单位原样保留。

```json
{
  "page_content": "演示数据，不能用于业务决策。COD ≤ 120 mg/L。",
  "metadata": {
    "doc_id": "DEMO-001",
    "document_title": "模拟进水限值",
    "plant": "青禾一号厂",
    "source_file": "DEMO-001.txt",
    "effective_date": "2026-01-02",
    "expiry_date": "2026-01-02"
  }
}
```

本课采用一条练习业务规则。查询日处于起止日之间才有效，起止两天都包含。未知生效日的记录需要复核，未知到期日表示没有已知截止，未知厂区无法匹配指定厂区。日期格式是 `YYYY-MM-DD`，无效日期或颠倒的起止日期会触发 `ValueError`。

## 从最小实现到完整示例

1. **先写两层字典。** 只用正文和编号练习字段归属。通过 `record["page_content"]` 读到证据，通过 `record["metadata"]["doc_id"]` 读到身份。然后按上表把标题、厂区、来源和日期补到第二层。

   ```python
   record = {
       "page_content": "COD ≤ 120 mg/L",
       "metadata": {"doc_id": "DEMO-001"},
   }
   print(record["metadata"]["doc_id"])  # DEMO-001
   ```

2. **先判定一份记录的日期。** 在 Python 中把日期串转为 `date` 后比较。这个最小演算只演示起止都有值的情况。把查询日改成次日，输出从 `True` 变成 `False`。

   ```python
   from datetime import date

   start = date.fromisoformat("2026-01-02")
   on = date.fromisoformat("2026-01-02")
   end = date.fromisoformat("2026-01-02")
   print(start <= on <= end)  # True
   ```

3. **补上空值与格式。** `parse_calendar_date()` 将解析结果用 `isoformat()` 转回字符串核对格式。这样可以拒绝 `20260102`，同时拒绝不存在的 `2026-02-30`。`make_document()` 在构造时校验日期和正文，保存 JSON 友好的日期字符串。`is_effective(document, on)` 接收已构造的文档和一个 `date` 对象，按上面的空值含义判断一条记录。此函数只负责时间。

   ```console
   python -m tutorials.ingestion.examples.lesson_01
   ```

   命令打印前面的完整 JSON，末行是 `查询日处于有效期：True`。在示例中省略两个日期再运行，JSON 里会出现两个 `null`，时间判定返回 `False`。 [示例源码](../examples/lesson_01.py)

## 独立练习

编辑 [exercises/lesson_01.py](../exercises/lesson_01.py) 的 `select_documents()`。练习入口的 `check_exercise()` 调用 `demo_documents()` 取得列表，再传入厂区和日期。主案例返回 `DEMO-002`、`DEMO-001` 对应的完整字典。结果不符时，先在单条记录上分别查看厂区比较和日期比较。

完成 `select_documents(documents, plant, at_date)`。输入是 `make_document()` 生成的文档列表、非空厂区字符串和查询日期。先解析查询日，再逐条检查厂区与时间。返回完整文档列表并保留输入顺序。保留每条原记录的内容，供下一个步骤读取。

练习使用 `demo_documents()` 的完整记录。所有记录的正文和标题与前面的表格一致，文件名为该行 `doc_id` 加 `.txt`。查询参数是厂区 `青禾一号厂`、日期 `2026-01-02`。

| 输入顺序 | `doc_id` | `plant` | `effective_date` | `expiry_date` | 预期 |
| --- | --- | --- | --- | --- | --- |
| 1 | DEMO-002 | 青禾一号厂 | 2026-01-01 | `None` | 保留，无已知截止日 |
| 2 | DEMO-003 | 青禾二号厂 | 2026-01-01 | `None` | 排除，厂区不同 |
| 3 | DEMO-001 | 青禾一号厂 | 2026-01-02 | 2026-01-02 | 保留，包含起止当天 |
| 4 | DEMO-004 | 青禾一号厂 | 2026-02-01 | `None` | 排除，尚未生效 |
| 5 | DEMO-005 | 青禾一号厂 | 2025-01-01 | 2025-12-31 | 排除，已经过期 |
| 6 | DEMO-006 | 青禾一号厂 | `None` | `None` | 排除，生效日待确认 |
| 7 | DEMO-007 | `None` | 2026-01-01 | `None` | 排除，厂区待确认 |

预期结果是 `[documents[0], documents[2]]`。先在纸上确定这两条，再写函数。将厂区改为青禾二号厂、日期改为 `2026-01-03` 后，应只返回 `[documents[1]]`。有效查询下的空列表应返回 `[]`，无效查询日期即使在空列表上也应触发 `ValueError`。 [练习模板](../exercises/lesson_01.py)

## 测试与验收

| 测试组 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 构造契约 | 比较完整字典，核对证据、可空键、日期格式和起止关系。 | 发布前统一字段形状，避免下游猜测键是否存在。 |
| 时间边界 | 分别用生效前一天、同一天和到期后一天判断单日规程。 | 防止交接当天少引用一份规程，或次日继续引用过期规程。 |
| 筛选与保序 | 核对两份完整结果以输入顺序返回。再换厂区和日期，比较第二次结果及筛选前后的输入。 | 候选引用需要完整元数据。选中的证据应随查询条件变化。 |
| 空输入与坏日期 | 合法日期加空语料返回 `[]`，坏日期加空语料抛错。 | 空数据与无效查询是两种不同的处理结果。 |

用第一条命令检查你自己的实现。未补全时会看到明确的 `NotImplementedError`，完成后应打印 `第 01 课练习通过`。第二条命令用相同的筛选断言检查参考实现，同时验证构造函数和时间边界。 [本课测试](../tests/test_lesson_01.py)

```console
python -m tutorials.ingestion.exercises.lesson_01
python -m unittest tutorials.ingestion.tests.test_lesson_01 -v
```

完成后再查看参考答案。执行 `python -m tutorials.ingestion.solutions.lesson_01` 应依次输出 `DEMO-002` 和 `DEMO-001`。 [参考答案](../solutions/lesson_01.py)

## 综合任务

在自己的练习稿里为青禾一号厂构造 `DEMO-008`，来源为 `DEMO-008.txt`，从 `2026-01-03` 起生效，没有已知到期日。正文和标题沿用样例。把它与单日有效的 `DEMO-001` 放在一起，分别查询 `2026-01-02` 和 `2026-01-03`。第一天只输出 `DEMO-001 / DEMO-001.txt`，第二天只输出 `DEMO-008 / DEMO-008.txt`。给交接当天补一条测试。

## 常见错误与排查

- 厂区一直取到 `None` 时，检查是否从 `document["metadata"]` 读取。
- 起止同一天的记录没有入选时，检查比较符号是否包含等号。
- 查询只返回 ID 时，回看契约。下游还需要完整证据与来源。
- 把日期对象直接交给 JSON 之前，先返回写入契约要求的日期字符串。

## 面试问题

1. 两份同名规程属于不同厂区，检索记录最少应保存哪些字段？
2. 为什么未知生效日和未知到期日需要不同的业务处理？
3. 如何用一条测试证明候选筛选不会改变后续组件收到的原始记录？

## 正式项目对照

- `SourceFile` 携带原件路径和稳定身份，`ParsedBlock` 保存来源位置和解析正文。下游通过 `_record()` 创建含 `page_content`、`metadata` 的检索记录。 [models.py](../../../src/ingest/models.py#L13) · [chunking.py](../../../src/ingest/chunking.py#L81)
- `normalize_source()` 统一元数据和日期，`active_on()` 在入库时依据有效期判断是否发布。正式项目的普通文档可缺失起止日，特定标准类型要求生效日与适用范围。本课按查询厂区和日期筛选是教学业务规则，现有检索入口按已发布快照检索。 [normalize.py](../../../src/ingest/normalize.py#L33) · [pipeline.py](../../../src/ingest/pipeline.py#L151) · [rag.py](../../../src/rag.py#L51)
- 下一课从文件目录得到来源文件路径，进一步解决同名文件的定位。 [第 02 课](02-scan.md)
