# 第 01 课 · 文档、正文与元数据

**学习层级**　必须独立掌握正文与元数据的区分。能够理解和修改文档字段。仅需了解生产项目中的修订号和原文坐标，本教程后续会动手实现。

## 企业问题

检索到一句「COD ≤ 120 mg/L」时，读者还需要知道它来自什么文件、适用哪个厂区、何时生效。青禾一号厂和本课数值均为虚构，供代码练习使用。真实资料中，公司接收标准、厂区工艺指标、合同约定可能同时采用不同口径，单看数值无法判断适用范围。

## 前置知识

会定义 Python 函数，能用字符串、列表和字典取值。将在命令行从仓库根目录运行 `python -m`。本课只用标准库。

## 技术原理

- `page_content` 承载可阅读、可检索的正文。原文中的 `≤` 和 `mg/L` 都有含义。
- `metadata` 承载适用范围、时间、来源和身份。`doc_id` 标识逻辑文档，`source_file` 是来源文件名。相同文件名可能出现在多个目录，实际回溯还要保存相对路径。
- 缺失厂区用 `None` 表示，写入 JSON 就是 `null`。查询若要求确定厂区，需要明确如何处理缺失值。
- `doc_id`、原始字节的 `file_hash`、`parent_id` 与 `chunk_id` 分别回答「哪份文档」「哪版文件」「哪个上下文」「哪段命中」。本课示范文档身份，哈希和分块编号由后续课程生成。

## 最小示例

在仓库根目录运行。

```bash
python -m tutorials.ingestion.examples.lesson_01
```

打开示例中的 `make_document()`，关注返回字典的两层结构和开头的空值检查。示例用 `ensure_ascii=False` 让中文直接可读。 [示例源码](../examples/lesson_01.py)

## 输入/输出与结果

输入是正文、教学编号 `DEMO-001`、标题、来源文件名和厂区。输出是一个字典的 JSON 表示。

```json
{
  "page_content": "演示数据，不能用于业务决策。COD ≤ 120 mg/L。",
  "metadata": {
    "doc_id": "DEMO-001",
    "document_title": "模拟进水限值",
    "plant": "青禾一号厂",
    "source_file": "acceptance_demo.txt"
  }
}
```

## 分步骤练习

1. 运行示例，找到正文中的比较符号以及元数据中的厂区字段。
2. 在临时 Python 会话调用 `make_document()`，省略 `plant`，确认字段值为 `None`。
3. 再次调用并传入空白正文，确认 Python 报出 `ValueError`。
4. 新建一条采用相同正文的虚构厂区记录，给不同业务文档分配不同的 `doc_id`。比较哪些字段随厂区变化。

## 独立代码任务

补全 `select_documents(documents, plant, at_date)`。输入为文档列表、厂区和 ISO 日期字符串。只保留 `metadata.plant` 精确匹配、具有 `effective_date` 且查询日处于有效区间的记录。生效日和到期日均包含在内，`expiry_date` 缺失表示无已知截止日期。保持列表顺序和输入记录内容。 [练习模板](../exercises/lesson_01.py) · [参考解答](../solutions/lesson_01.py)

## 常见错误与排查

- `.get("plant")` 一直返回 `None` 时，检查访问的是文档字典还是 `document["metadata"]`。
- 中文显示为 `\uXXXX` 时，查看 JSON 序列化是否传入 `ensure_ascii=False`。
- 筛选结果缺少生效当天的记录时，确认比较使用 `<=`。日期无效时，从输入数据检查 `YYYY-MM-DD` 格式和日历有效性。

## 验收标准

- 能从返回字典中分别读出正文、编号、厂区和来源文件，缺失厂区仍可序列化。
- `make_document()` 拒绝空正文。独立作业能排除厂区不匹配、尚未生效、已过期以及生效日缺失的记录。
- 输入列表在筛选前后的内容和顺序一致。可运行 `python -m tutorials.ingestion.solutions.lesson_01` 验证参考解答输出 `DEMO-001`。

## 正式项目对照

- `SourceFile` 在入库开始时携带原件路径、稳定编号、哈希与元数据。`ParsedBlock` 保存文本、标题路径、源位置和可选表格。示例将正文和元数据合在一个字典中，方便观察检索记录需要哪些信息。 [models.py · SourceFile / ParsedBlock](../../../src/ingest/models.py#L13)
- `normalize_source()` 从来源对象生成 `source_file`、`source_relpath`、`file_hash` 与 `revision_id`，补齐可空的部门、厂区和版本。标准类型另要求 `standard_ref`、`limit_basis`、生效日及适用范围。`active_on()` 计算日期有效性，普通生产文档允许缺失起止日期。 [normalize.py · normalize_source / active_on](../../../src/ingest/normalize.py#L33)
- `validate_corpus()` 发布前检查文档元数据和父子块引用。第 02 课将从目录发现 `source_file` 和相对路径。 [validate.py · validate_corpus](../../../src/ingest/validate.py#L43) · [第 02 课](02-scan.md)

## 面试问题

1. 两家公司各有一份 `进水标准.docx`。哪些字段能确认检索结果来自哪份原文？
2. 为什么 `doc_id` 和 `file_hash` 需要分别保存？原件修订后，各自应该如何变化？
3. 厂区或生效日为空时，检索使用者应如何知道结论的适用范围还需要核实？
