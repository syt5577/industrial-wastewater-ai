# 第 05 课 · 规范解析块并保留原文含义

## 企业问题与本课目标

外委污水材料的换行符和版本字段可能不同。**本课目标是把第 04 课的解析块规范为下游能直接使用的记录，同时保留原文中的技术表达和定位。** 青禾一号厂及全部限值均为虚构。

前置知识是 `str.replace()`、字典复制和 `None`。完成第 04 课并理解为什么不同格式使用各自的来源定位。 [第 04 课](04-dispatcher.md)

- **A级 · 理解、修改和调试**　统一换行与缺失字段，保持比较符、单位、小数精度和来源。
- **B级 · 理解设计并能阅读和调用**　说明换行替换顺序、可空字段和日历校验怎样影响重复运行。
- **C级 · 了解即可**　知道正式标准类文档还要核对限值口径、生效日期及适用范围。

## 跟着数据走

不同班组导出的规程可能使用不同换行符，技术值和原文位置仍需原样流转。本课入口直接使用 [示例文件](../examples/lesson_05.py) 中定义的块与元数据。块形状沿用第 04 课的 `kind`、`text` 和 `source`。入口先打印原文字串的转义形式，再输出合并后的记录。观察原文中的 `\r\n` 和 `\r` 如何变为 `\n`，同时核对输出的 `source.line_start` 仍为 3、`version` 为 `null`。可以先将链式 `replace()` 拆成两次赋值，分别查看中间值。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_05`。

## 输入、字段与预期输出

示例采用原文件第 3–5 行的一段合成文本。`block` 沿用上一课的结构。直接用 Python 字符串构造混合换行，因为 TXT 的 `Path.read_text()` 通常已经将常见换行统一。可在 `repr()` 输出中看到 `\r\n` 和 `\r`。

```python
block = {
    "kind": "text",
    "text": "青禾一号厂（合成数据）\r\nCOD ≤ 120 mg/L（虚构限值）\r取样后核对 pH 6–9。",
    "source": {"line_start": 3, "line_end": 5},
}
fields = {"doc_id": "DEMO-QH-001", "plant": "青禾一号厂", "effective_date": "2026-01-15"}
```

| 字段 | 处理规则 |
| --- | --- |
| `text` | 先把 CRLF 换成 LF，再把独立 CR 换成 LF。内部空格、符号、数值和单位照原文保留 |
| `kind`、`source` | 类型和原件定位沿用解析结果，定位字典复制到新记录 |
| `metadata.plant`、`metadata.version`、`metadata.effective_date` | 缺失补 `None`。生效日有值时须是合法的 `YYYY-MM-DD` 字符串 |
| `metadata.doc_id` 等已提供字段 | 保留原值 |

预期输出中的 `\n` 是 JSON 对换行的表示，`null` 对应 Python 的 `None`。

```json
{
  "kind": "text",
  "text": "青禾一号厂（合成数据）\nCOD ≤ 120 mg/L（虚构限值）\n取样后核对 pH 6–9。",
  "source": {"line_start": 3, "line_end": 5},
  "metadata": {"doc_id": "DEMO-QH-001", "plant": "青禾一号厂", "effective_date": "2026-01-15", "version": null}
}
```

## 从最小实现到完整示例

1. **先观察两个换行。** 在 `"A\r\nB\rC"` 中，CRLF 和独立 CR 各表示一个换行。如果先单独替换 CR，第一个换行会变成两个 LF。

   ```python
   from tutorials.ingestion.examples.lesson_05 import normalize_text

   raw = "A\r\nB\rC"
   print(repr(normalize_text(raw)))  # 'A\nB\nC'
   ```

2. **分开处理元数据。** 复制输入字典，用 `setdefault(key, None)` 填可空字段。若提供日期，将其解析为 `date`，再用 `.isoformat()` 检查是否与原字符串相同。这样既能发现 `2026-02-30`，也能拒绝格式不同的 `20260201`。
3. **重组一条解析记录。** 将规范化后的正文和元数据放到新记录，并携带原件的行号。再次运行规范化应得到相同内容。

   ```console
   python -m tutorials.ingestion.examples.lesson_05
   ```

   首行显示混合换行的输入，随后打印上面的完整 JSON。 [示例源码](../examples/lesson_05.py)

## 独立练习

编辑 [exercises/lesson_05.py](../exercises/lesson_05.py) 的 `prepare_record(block, metadata)`。自测在内存中建立从第 12–14 行来的文本块和字段字典。调用后应看到统一的换行、未变的来源、保留的 `0.10%` 与可空日期。若断言显示输入被改动，检查是否直接写进了调用方的字典。

完成 `prepare_record(block, metadata)`。调用两种规范化函数，返回含 `kind`、`text`、`source`、`metadata` 的新字典。保留其他已有块字段，并创建新的来源和元数据字典。成功与失败两种情况下，调用方都可以继续使用原字典。

```python
block = {
    "kind": "text",
    "text": "青禾一号厂（演练）\r\nCOD ≤ 120 mg/L\r核对 pH 6–9 与回流比 0.10%。",
    "source": {"line_start": 12, "line_end": 14},
}
fields = {"doc_id": "DEMO-QH-002", "effective_date": None}
```

预期输出如下。明确给出的 `None` 保留，未提供的厂区和版本补 `None`。将生效日换成 `2026-02-30` 会触发 `ValueError`。

```json
{
  "kind": "text",
  "text": "青禾一号厂（演练）\nCOD ≤ 120 mg/L\n核对 pH 6–9 与回流比 0.10%。",
  "source": {"line_start": 12, "line_end": 14},
  "metadata": {"doc_id": "DEMO-QH-002", "plant": null, "version": null, "effective_date": null}
}
```

[练习模板](../exercises/lesson_05.py)

## 测试与验收

| 检查 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 正文保真 | 比较整个正文，确认 `≤`、`mg/L`、`6–9`、`0.10%` 以及空格保留 | 限值、范围和单位改变会影响引用 |
| 来源和输入保护 | 比较字段内容，检查来源字典和元数据字典的对象身份 | 后续组件能回查原件，也可继续使用原解析结果 |
| 日期与缺值 | 检查显式 `None`、缺失字段以及不存在的日期 | 入库任务能够区分信息未知与输入无效 |
| 重复转换 | 把规范化结果再次交给同一个函数，比较完整输出 | 重跑时可以复用同一字段契约 |

第一条命令检查你的函数，补全后应打印 `第 05 课练习通过`。第二条命令用同一组断言检查答案，同时测试示例的规范化函数。 [练习与示例测试](../tests/test_lessons_04_06.py)

```console
python -m tutorials.ingestion.exercises.lesson_05
python -m unittest tutorials.ingestion.tests.test_lessons_04_06.NormalizationTests -v
```

可运行 `python -m tutorials.ingestion.solutions.lesson_05` 查看参考实现生成的记录。 [参考答案](../solutions/lesson_05.py)

## 综合任务

从第 04 课取得第二个解析块，传入元数据 `{"doc_id": "DEMO-QH-001", "effective_date": "2026-01-15"}`。对初次结果再运行一次转换，打印两次结果的相等判断、正文和来源。预期相等判断是 `True`，正文是 `COD ≤ 120 mg/L（虚构限值）`，来源是 `{"line_start": 3, "line_end": 3}`，并且 `metadata.version` 为 `None`。再把 `record["text"]` 交给第 06 课，保留 `record["source"]` 以便回查。

## 常见错误与排查

- 一个 CRLF 变成两个换行时，检查是否先替换了独立 CR。
- 原文的比较符、范围或小数位发生变化时，检查是否对整段应用过字符折叠、数字转换或空格压缩。
- 无效日期被接受时，查看是否使用了日历解析及 ISO 格式比对。
- 多次处理前后记录一同改变时，检查返回字典是否复用了来源或元数据对象。

## 面试问题

1. 为什么保留 `0.10%` 的文字表示仍有价值？怎样另存可比较的数值？
2. 原始字节哈希和规范文本哈希分别检测什么变化？

## 正式项目对照

- `normalize_source()` 统一正式元数据与日期，设置原件路径、`doc_id`、`revision_id` 与 `file_hash`。特定标准类型还要求标准依据、限值口径、生效日期及适用范围。教学示例只练习换行、日期格式和可空字段。 [正式元数据实现](../../../src/ingest/normalize.py#L33)
- 正式管道在解析文件前规范化 `SourceFile`，正文换行处理在切片函数中进行。原件哈希依据原始文件字节。下一课在保留正文技术表达的基础上比较切片边界。 [正式调用链](../../../src/ingest/pipeline.py#L151) · [正式正文规范化](../../../src/ingest/chunking.py#L56) · [第 06 课](06-chunking.md)
