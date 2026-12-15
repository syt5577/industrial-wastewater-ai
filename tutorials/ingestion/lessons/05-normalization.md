# 第 05 课　规范化

## 企业问题

来自不同操作系统的外委污水材料可能用不同换行符，盘点表也可能缺少版本。接收时要统一能确定的结构，同时原样保留指标、比较符、口径和单位。青禾一号厂及本课 COD ≤ 120 mg/L 均为虚构示例。

## 前置知识

完成第 03、04 课。理解 `str.replace()`、字典复制和 `None`，知道来源行号是解析阶段生成的。

- **必须独立掌握**　区分正文、元数据和来源定位，写出保留技术符号的换行规范化函数。
- **能够理解和修改**　调整可空字段或日期校验，并用回归用例验证来源位置。
- **仅需了解**　正式项目如何校验标准类文档的生效范围。

## 技术原理

| 层 | 可执行操作 | 工业文本示例 |
| --- | --- | --- |
| 正文 | 把 `\r\n` 和独立 `\r` 转换为 `\n` | 保留 `≤`、`mg/L`、`pH 6–9` 和 `0.10` |
| 元数据 | 为未提供的字段补 `None`，校验真实日历日期 | 未提供版本时写 JSON `null`，日期 `2026-02-30` 报错 |
| 来源 | 携带解析结果中的定位 | 正文换行规范化后仍保留原件上对应的行号 |

先替换双字符的 CRLF，再替换单独 CR，避免原来的一行变成两行。字段缺失、字段无效与信息待确认是不同状态。真实日期格式有助于可靠比较生效日期，厂区和告知范围则应来自可信元数据。

## 最小示例

`normalize_text(text)` 返回新字符串。`normalize_metadata(values)` 先复制传入的字典，为 `plant`、`version` 和 `effective_date` 补齐缺失键，再用日历日期验证已提供的生效日期。[完整示例](../examples/lesson_05.py)

```python
def normalize_text(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")
```

### 输入与输出

正文输入使用混合换行，元数据输入有 `doc_id`、厂区和生效日期。

```python
text = "青禾一号厂（合成数据）\r\nCOD ≤ 120 mg/L（虚构限值）\r取样后核对 pH 6–9。"
fields = {"doc_id": "DEMO-QH-001", "plant": "青禾一号厂", "effective_date": "2026-01-15"}
```

```bash
python -m tutorials.ingestion.examples.lesson_05
```

JSON 输出中的 `\n` 表示换行，`version` 为 `null`。

```json
{
  "text": "青禾一号厂（合成数据）\nCOD ≤ 120 mg/L（虚构限值）\n取样后核对 pH 6–9。",
  "metadata": {
    "doc_id": "DEMO-QH-001",
    "plant": "青禾一号厂",
    "effective_date": "2026-01-15",
    "version": null
  }
}
```

## 分步骤练习

1. 给 `normalize_text()` 传入 `"记录\r\n\r核对"`，用 `repr()` 查看两个换行是否保留。
2. 把示例日期换成 `20260201`、`2026-02-30`，观察错误，再换成 `2026-02-01`。
3. 加入 `"触发条件 ≥ 0.10 mg/L，pH 6–9。"`，逐字检查输出中的比较符、范围和小数精度。

## 独立代码任务

编写 `prepare_record(block, metadata)`。返回一条新记录，复制 `source`，调用本课两个函数填充正文和元数据。用 `assert` 检查原记录仍含原先的 CRLF，原字典中没有新增版本字段，并验证新记录的来源行号不变。[练习](../exercises/lesson_05.py) · [参考答案](../solutions/lesson_05.py)

```bash
python -m tutorials.ingestion.exercises.lesson_05
```

## 常见错误与排查

| 现象 | 排查 |
| --- | --- |
| CRLF 被转换为两个换行 | 检查是否先处理了独立的 `\r` |
| `≤` 或 `6–9` 被改写 | 检查是否使用了全局正则或兼容字符折叠 |
| 不存在的日期通过校验 | 每次用 `date.fromisoformat()` 解析，并与 ISO 输出精确比对 |
| 多一条记录时前一条的元数据一同改变 | 检查多个记录是否共享同一个可变字典 |

## 验收

- 技术数字、比较符、单位和范围与原文一致。
- 原文件行号及输入字典保留，输出使用新记录。
- 缺失字段可序列化为 `null`，非法日期需要明确报错。

## 正式项目的实现

- `src/ingest/normalize.py` 中的 `normalize_source()` 管理 `doc_id`、`revision_id`、`file_hash`、原件路径等由管道赋值的字段。标准类文档还要求标准依据、限值口径、生效日期及适用范围或厂区。`active_on()` 按生效和失效日期判断版本是否有效。本课仅练习缺值和日期规范，未实现标准类业务审批。[正式元数据实现](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/normalize.py#L10-L84)
- 真实流程先规范化 `SourceFile` 元数据，解析正文后在 `src/ingest/chunking.py` 用 `_normalize()` 转换块的换行符，保留内部标点、范围、比较符和 Unicode 单位。教学示例把两种转换放在同一个文件中展示。[正式元数据调用](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/pipeline.py#L154-L170) · [正式文本规范化](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/chunking.py#L56-L58)

## 面试题

1. 为什么在入库时保留 `0.10 mg/L` 的原始表达？如何同时为结构化查询保存数值？
2. 缺失厂区的处理标准能否直接作用于所有厂区？管道中哪一步应拦下它？
3. 原始文件字节的哈希和规范化文本哈希分别适合判断什么变化？
