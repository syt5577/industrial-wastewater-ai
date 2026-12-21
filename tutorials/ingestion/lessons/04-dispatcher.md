# 第 04 课 · 把文件分发给对应的解析器

## 企业问题与本课目标

青禾一号厂的演练资料有值班日志、Word 操作说明、Excel 表格和 PDF。**本课目标是让调用方用同一个函数处理不同格式，并能判断失败发生在分发还是读取阶段。** 青禾一号厂及全部限值均为虚构。

前置知识是第 02 课的目录扫描和第 03 课的格式解析。TXT 分发及本课练习只用标准库。 [第 02 课](02-scan.md) · [第 03 课](03-formats.md)

- **A级 · 理解、修改和调试**　从路径查到解析函数，调用并原样返回解析块，区分未知后缀和读取失败。
- **B级 · 理解设计并能阅读和调用**　理解扫描名单与分发表的关系，知道何时会加载可选格式的依赖。
- **C级 · 了解即可**　知道正式分发器还可以接收格式参数和 OCR 实例。

## 跟着数据走

采购、生产和化验交接的文件格式不同，入库入口需要把它们交给合适的读取器。示例入口把模块里的 `DEMO_TEXT` 写到临时的 `青禾接收演示.TXT`，再把 `Path` 交给 `parse()`。函数取小写后缀，查 `PARSERS` 得到函数对象，再真正读取文件。终端前两条块的来源分别是第 1 行和第 3 行，随后可辨别空文件、不支持后缀和不存在文件。毕业项目在扫描拿到路径后调用同一个分发器。 [教学入口](../examples/lesson_04.py) · [毕业项目](../capstone.py#L85)

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_04`。

## 输入、字段与预期输出

`parse(path: Path) -> list[dict]` 接收一个路径。`Path.suffix.lower()` 提供带点的小写后缀。输出按原文顺序排列，每个块有 `kind`、`text` 和 `source`。具体来源字段由第 03 课的解析器提供。

| 扩展名 | 函数 | `source` 中的定位 |
| --- | --- | --- |
| `.txt` | `parse_txt` | `line_start`、`line_end` |
| `.docx` | `parse_docx` | `block`，表格还有 `table` |
| `.xlsx` | `parse_xlsx` | `sheet`、`range` |
| `.pdf` | `parse_pdf` | `page`。缺少可读文本层时可能返回 `kind="needs_review"` 的块 |

示例文件 `青禾接收演示.TXT` 含下面三行，第二行空白。练习中的 `青禾演练.LOG` 与 `青禾演练.TXT` 使用同一份内容。

```text
青禾一号厂（合成数据）

COD ≤ 120 mg/L（虚构限值）
```

三个文件分别解析后的预期内容如下。正文块使用一基、闭区间行号。

```json
[
  {"kind": "text", "text": "青禾一号厂（合成数据）", "source": {"line_start": 1, "line_end": 1}},
  {"kind": "text", "text": "COD ≤ 120 mg/L（虚构限值）", "source": {"line_start": 3, "line_end": 3}}
]
```

还有三种结果可用于辨别代码走到了哪里。

| 输入 | 预期结果 | 发生位置 |
| --- | --- | --- |
| 存在且只有一个换行符的 `空白.txt` | `[]` | TXT 解析器完成读取，未发现正文 |
| `不支持.bin` | `ValueError` | 分发表没有这个后缀 |
| 不存在的 `缺失.txt` | `FileNotFoundError` | 已进入 TXT 解析器，文件读取失败 |

## 从最小实现到完整示例

1. **先取后缀。** `Path("青禾接收演示.TXT").suffix` 是 `.TXT`，调用 `.lower()` 后变成 `.txt`。字典键使用同一种写法。
2. **查到函数之后再读文件。** 字典保存的值是函数对象 `parse_txt`。`routes.get(".txt")` 得到的值可以调用，`routes.get(".bin")` 得到 `None`。

   ```python
   from pathlib import Path
   from tutorials.ingestion.examples.lesson_03 import parse_txt

   path = Path("青禾接收演示.TXT")
   routes = {".txt": parse_txt}
   handler = routes.get(path.suffix.lower())
   print(handler is parse_txt)  # True
   ```

3. **补齐其他格式和失败分支。** 完整示例先判断路由是否存在，再用 `handler(path)` 读取。每种可选格式的库由对应解析函数内部导入。`.txt` 路由可以在只安装 Python 的环境运行。

   ```console
   python -m tutorials.ingestion.examples.lesson_04
   ```

   命令先打印上面的 JSON，再逐行打印 `空白.txt 返回 []`、`不支持.bin 触发 ValueError` 和 `缺失.txt 触发 FileNotFoundError`。 [示例源码](../examples/lesson_04.py)

## 独立练习

编辑 [exercises/lesson_04.py](../exercises/lesson_04.py) 的 `parse_with_logs(path)`。自测用同一文本生成 `.LOG` 和 `.TXT` 两份文件。两次调用应返回同样的两条记录及行号。如果 `.LOG` 已被分发但扫描找不到它，再检查扫描者传入的后缀集合。

完成 `parse_with_logs(path: Path) -> list[dict]`。先复制示例的 `PARSERS`，把 `.log` 对应到 `parse_txt`，用复制后的映射完成查找和调用。保留已有路由以及解析错误原有的类型。

练习校验第一个输入表格后的两条完整记录，适用于 `.LOG` 和 `.TXT`。内容只有一个换行符的 `空白.log` 返回 `[]`。无扩展名和 `不支持.bin` 均应触发 `ValueError`。不存在的 `缺失.log` 必须进入新路由并报告 `FileNotFoundError`。 [练习模板](../exercises/lesson_04.py)

## 测试与验收

| 检查 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 两个路由、相同块格式 | 比较 `.LOG` 和 `.TXT` 的完整内容及行号 | 下游可以用同一种方式读取正文和定位 |
| 三种失败结果 | 对照空列表、未知后缀和读取错误 | 批处理据此区分空文档、配置遗漏和文件缺失 |
| 原映射的内容 | 在练习运行前后比较 `PARSERS` | 教学函数的扩展不会改变其他调用方接受的格式 |
| 选择单个可选解析器 | 用替身测试确认 `.PDF` 原路径仅交给 PDF 函数一次 | 分发层无需安装各格式依赖就能测试 |

第一条命令检查你自己的函数，补全后应打印 `第 04 课练习通过`。第二条命令使用同一组练习断言检查参考实现，还会测试示例的原有路由。 [练习与示例测试](../tests/test_lessons_04_06.py)

```console
python -m tutorials.ingestion.exercises.lesson_04
python -m unittest tutorials.ingestion.tests.test_lessons_04_06.DispatcherTests -v
```

完成后可用 `python -m tutorials.ingestion.solutions.lesson_04` 查看 `.LOG` 返回的两条记录。 [参考答案](../solutions/lesson_04.py)

## 综合任务

在临时目录创建 `青禾.TXT` 和 `青禾.LOG`，两份文件都写入前面的三行合成文本。分别用第 02 课的 `scan_files()` 接收 `{".txt"}` 和 `{".txt", ".log"}`。首次扫描得到 1 条路径，第二次得到 2 条。对第二次输出调用练习函数，打印各文件第二块的正文及 `source`。两条正文都应是 `COD ≤ 120 mg/L（虚构限值）`，定位均为 `{"line_start": 3, "line_end": 3}`。第 05 课会消费这个带正文和来源的块。

## 常见错误与排查

- 大写扩展名报错时，检查查找时用的是 `.suffix.lower()`，并确认映射键带点。
- 导入模块就尝试读文件时，检查字典定义里是否写成了 `parse_txt(path)`。
- PDF 扫描页出现空 `text` 时，先看 `kind` 是否为 `needs_review`。
- 编辑分发表后扫描遗漏某个格式时，检查扫描调用传入的后缀集合。

## 面试问题

1. 添加一种新格式时，扫描器、分发器、格式解析器各负责哪一步？
2. 如何区分读取失败和解析成功但无正文？它们需要怎样记录？

## 正式项目对照

- 正式 `parse(path, options, ocr=...)` 支持 Markdown 和格式配置。其 `ParsedDocument` 包含有序的 `ParsedBlock` 与结构化的 `Issue`。教学示例以字典和直接异常集中演示路由。 [正式分发函数](../../../src/ingest/parsers/__init__.py#L14) · [数据模型](../../../src/ingest/models.py#L26)
- 正式 `_process()` 在解析问题和源文件哈希通过核验后调用切片。下一课将保持同一来源定位，规范解析块的正文和元数据。 [正式调用链](../../../src/ingest/pipeline.py#L91) · [第 05 课](05-normalization.md)
