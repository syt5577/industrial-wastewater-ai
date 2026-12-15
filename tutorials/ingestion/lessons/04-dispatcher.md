# 第 04 课　解析器分发

## 企业问题

青禾一号厂的培训资料由值班日志、Word 操作说明、Excel 表格和 PDF 附件组成。下游需要用同一种方式接收正文和来源位置。青禾一号厂及本课数值均为虚构，其中 COD ≤ 120 mg/L 仅用于演示。

## 前置知识

完成第 02 课的目录扫描和第 03 课的格式解析。能用 `Path.suffix` 取扩展名，能把函数放入字典并按键调用。

- **必须独立掌握**　写出按扩展名分发的函数，并定位分发失败和解析失败。
- **能够理解和修改**　给合成日志增加路由，验证输入和输出字段。
- **仅需了解**　正式管道如何将格式配置或 OCR 实例交给解析器。

## 技术原理

| 步骤 | 输入 | 输出 |
| --- | --- | --- |
| 扫描 | 根目录和允许的扩展名 | 待处理文件路径 |
| 分发 | 一个 `Path` | 按扩展名选中的解析函数 |
| 解析 | 被选中的文件 | 按原文先后排序的 `list[dict]` |

统一的记录至少包含 `kind`、`text` 和 `source`。TXT 的 `source` 是行号，PDF 是页码，XLSX 是工作表与单元格范围。调用方根据来源类型取相应字段。解析函数已经选定后，编码错误、文件损坏和可选依赖缺失会从该函数抛出。扩展名是路由依据，文件是否符合该格式仍由解析器验证。

## 最小示例

`PARSERS` 存储扩展名和函数的映射。第 03 课解析器把可选依赖的导入放在对应函数里，运行本课 TXT 例子只需要 Python 标准库。[完整示例](../examples/lesson_04.py)

```python
def parse(path):
    parser = PARSERS.get(path.suffix.lower())
    if parser is None:
        raise ValueError(f"未支持的扩展名 {path.suffix}")
    return parser(path)
```

### 输入与输出

示例在临时目录写入下面三行，第二行空白。后缀故意使用大写 `.TXT`。

```text
青禾一号厂（合成数据）

COD ≤ 120 mg/L（虚构限值）
```

在仓库根目录运行。

```bash
python -m tutorials.ingestion.examples.lesson_04
```

输出包含两条正文记录。每条的行号都从原文件的第 1 行起计算。

```json
[
  {"kind": "text", "text": "青禾一号厂（合成数据）", "source": {"line_start": 1, "line_end": 1}},
  {"kind": "text", "text": "COD ≤ 120 mg/L（虚构限值）", "source": {"line_start": 3, "line_end": 3}}
]
```

## 分步骤练习

1. 在示例中打印 `path.suffix` 和 `path.suffix.lower()`，观察查字典之前的值。
2. 用仅有名称的 `Path("不支持.bin")` 调用 `parse()`，确认它在尝试读文件前就抛出 `ValueError`。
3. 把不存在的 `Path("缺失.txt")` 交给 `parse()`，确认扩展名可以路由，随后 TXT 解析器报告文件缺失。

## 独立代码任务

在 `parse_with_logs(path: Path) -> list[dict]` 中复制路由表，将 `.log` 指向 TXT 解析器。在临时目录生成一份合成的 `.LOG` 值班日志。运行代码并核对第一条来源行号。额外检查无扩展名路径仍会显式报错。[练习](../exercises/lesson_04.py) · [参考答案](../solutions/lesson_04.py)

```bash
python -m tutorials.ingestion.exercises.lesson_04
```

## 常见错误与排查

| 现象 | 排查 |
| --- | --- |
| `.TXT` 报未支持 | 检查映射键是否带点，分发时是否调用了 `.lower()` |
| 读 TXT 时提示缺少 Excel 库 | 检查是否在模块顶层导入可选第三方库 |
| 名称以 `.pdf` 结尾的文件仍解析失败 | 核对文件是否真为 PDF、是否损坏、是否为扫描件，再查看对应解析器的错误 |

## 验收

- 大写和小写扩展名应命中同一解析函数。
- 已支持的格式应保留自己的来源定位字段。
- `.LOG` 扩展只作用于练习路由。示例的 `PARSERS` 内容保持原样。
- 不支持的扩展名应得到可理解的异常。

## 正式项目的实现

- `src/ingest/parsers/__init__.py` 中的 `parse(path, options, ocr=...)` 还支持 Markdown，可向解析器传入配置和 OCR 实例。其产物为 `ParsedDocument`，包含有序 `ParsedBlock` 与结构化 `Issue`。本课使用轻量字典和直接异常，把分发机制独立出来练习。[正式分发函数](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/parsers/__init__.py#L14-L25) · [正式数据类型](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/models.py#L1-L38)
- `src/ingest/pipeline.py` 中的 `_process()` 把文件配置传给解析器，检查解析问题和源文件哈希，再调用切片。格式失败可以按文件追踪，解析器无需负责批处理策略。[正式调用链](https://github.com/syt5577/industrial-wastewater-ai/blob/725263affa894aa5f8a3d3541324bae423e2a474/src/ingest/pipeline.py#L91-L108)

## 面试题

1. 支持一种新格式时，扫描的扩展名列表、分发表和解析器各需要什么改动？
2. 为什么分发能依据后缀，格式验证仍应该在解析器中完成？
3. 批处理中一个文件读取失败时，报告应保存哪些字段才能便于重试？
