# 第 02 课 · 从文件目录获得正文与可回查路径

## 企业问题与本课目标

同名规程可能分散在不同目录。批量读取时，一份损坏的文件也不能抹掉其他来源的读取结果。本课只解决一个问题。**给定一个资料根目录，按稳定顺序读出 TXT 正文，并用同一套相对路径标明成功来源和读取失败。** 使用第 01 课的虚构文档 `DEMO-001`。 [第 01 课](01-document.md)

前置知识是循环、字典、集合和基本异常处理。本课只用标准库。

- **A级 · 理解、修改和调试**　用 `Path` 打开文件，用 `relative_to().as_posix()` 记录相对路径，逐文件隔离读取失败。
- **B级 · 理解设计并能阅读和调用**　解释后缀过滤、稳定排序和 `utf-8-sig`，能指出为什么扫描与读取会在不同阶段失败。
- **C级 · 了解即可**　知道正式项目会检查 Unicode 和大小写路径冲突，识别 Windows 重解析点并记录改名。

## 跟着数据走

工艺规程和归档记录经常同名，来源需要保留目录。同一个示例有两条数据路径。无参数运行时，`examples/lesson_02.py` 的入口把 `FIXTURES` 目录传给 `scan_files()`，终端列出 `acceptance_demo.txt`、`capstone/异常处置.txt` 和 `capstone/接收规程.txt`。跟练时，`make_reading_fixture(root)` 会把正常文件、坏编码文件和干扰项写进临时目录。扫描先返回可打开的 `Path`，逐文件读取再将相对路径与正文或错误配成一条记录。输出形状见下节。

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_02`。

## 输入、字段与预期输出

把下面的练习目录作为 `root`，用 `{".txt"}` 筛选。示例中的 `make_reading_fixture(root)` 会生成这棵目录。

```text
练习目录/
├── 制度/
│   ├── 01-损坏.txt
│   ├── 02-DEMO-001.TXT
│   ├── 03-备注.txt
│   ├── ~$锁.txt
│   └── 说明.csv
└── .草稿/
    └── 旧版.txt
```

`scan_files()` 返回三个绝对 `Path` 对象。下面用相对路径显示完整顺序。

```text
制度/01-损坏.txt
制度/02-DEMO-001.TXT
制度/03-备注.txt
```

| 候选文件 | 原始数据 | 读取预期 |
| --- | --- | --- |
| `制度/01-损坏.txt` | 单字节 `0xff` | `UnicodeDecodeError` |
| `制度/02-DEMO-001.TXT` | UTF-8 BOM 加「演示数据，不能用于业务决策。COD ≤ 120 mg/L。」 | 正文保留比较符和单位 |
| `制度/03-备注.txt` | UTF-8 字节「适用点位为模拟进水取样点。」 | 正常返回正文 |

`read_sources(root)` 返回 `(records, issues)`。成功项的 `text` 是解码后的正文，失败项的 `error` 是异常类名。两类记录的 `source_relpath` 都相对于同一个根目录，使用 `/` 分隔。将这次返回转为 JSON 会得到如下结果。

```json
[
  [
    {
      "source_relpath": "制度/02-DEMO-001.TXT",
      "text": "演示数据，不能用于业务决策。COD ≤ 120 mg/L。"
    },
    {
      "source_relpath": "制度/03-备注.txt",
      "text": "适用点位为模拟进水取样点。"
    }
  ],
  [
    {
      "source_relpath": "制度/01-损坏.txt",
      "error": "UnicodeDecodeError"
    }
  ]
]
```

## 从最小实现到完整示例

1. **先从绝对路径得到记录里的位置。** 把下面的例子放进 Python 解释器。这一步仅演示路径运算，即使文件尚未创建，也能算出相同结果。

   ```python
   from pathlib import Path

   root = Path.cwd() / "练习目录"
   path = root / "制度" / "02-DEMO-001.TXT"
   print(path.suffix.lower())                  # .txt
   print(path.relative_to(root).as_posix())    # 制度/02-DEMO-001.TXT
   ```

2. **沿目录只保留候选文件。** `scan_files()` 先递归目录，再用后缀筛选普通文件。读到隐藏目录时修改 `subdirs[:]`，使遍历器跳过整棵子树。最后按相对路径排序。由此得到的第一个候选是 `01-损坏.txt`，编码是否有效要等读取才知道。
3. **分别观察两种文件的读取。** 执行下面的命令，前三行是候选相对路径，末行是 `02-DEMO-001.TXT` 的正文。函数用 `read_text(encoding="utf-8-sig")` 读取，兼容有无 BOM 的 UTF-8 文件。

   ```console
   python -m tutorials.ingestion.examples.lesson_02 --demo
   ```

4. **在循环中手推三次状态。** 读取 `01-损坏.txt` 时严格解码失败，问题列表增加一项，成功列表仍为空。读取 `02-DEMO-001.TXT` 后成功列表有一项，读取 `03-备注.txt` 后有两项。若 `except` 捕获的变量叫 `error`，`type(error).__name__` 会得到 `UnicodeDecodeError` 这样的类名。要得到上述结果，异常处理应放在单次读取周围，出错后进入下一次循环。 [示例源码](../examples/lesson_02.py)

## 独立练习

编辑 [exercises/lesson_02.py](../exercises/lesson_02.py) 的 `read_sources(root)`。自测先建临时目录再调用函数，预期得到两条正文记录和一条 `UnicodeDecodeError` 问题记录。若第一份文件失败后两张列表都为空，检查异常捕获是否包在单文件循环内。

完成 `read_sources(root)`。参数 `root` 是一个存在的普通目录。调用 `scan_files(root, {".txt"})` 获取候选。逐个计算相对路径，再用 `Path.read_text(encoding="utf-8-sig")` 读取文件。读取成功时将相对路径和正文放入 `records`。遇到 `UnicodeDecodeError` 或打开失败的 `OSError` 时，把相对路径和异常类名放入 `issues`，继续下一文件。

返回 `(records, issues)`，两张列表各自保留扫描顺序。空目录返回 `([], [])`。路径扫描阶段的异常交给调用方处理。读取前后原始文件字节保持一致。 [练习模板](../exercises/lesson_02.py)

## 测试与验收

| 测试 | 核对内容 | 工程理由 |
| --- | --- | --- |
| 目录扫描 | 后缀大小写兼容，跳过锁文件、隐藏目录和链接，路径稳定排序 | 同一目录多次读取应获得同样的候选位置。 |
| 先失败后成功 | 解码失败和模拟的文件打开失败均能定位，后续文件仍返回正文 | 一份坏文件出现时，后续文件仍可以进入质量检查。 |
| 编码与只读 | BOM 不出现在正文，原件字节保持一致 | 原件应能供业务方回查，中文和比较符号需要完整保留。 |
| 空目录 | 返回两个空列表 | 调用者可沿用同一个结果结构。 |

第一条命令验证你写的练习函数。尚未实现时会提示 `请完成 read_sources`，完成后应打印 `第 02 课练习通过`。第二条命令验证扫描并用同一套验收检查参考实现。 [验收测试](../tests/test_lessons_01_03.py)

```console
python -m tutorials.ingestion.exercises.lesson_02
python -m unittest tutorials.ingestion.tests.test_lessons_01_03 -v
```

独立完成后，执行 `python -m tutorials.ingestion.solutions.lesson_02` 可核对本课的完整 JSON。 [参考答案](../solutions/lesson_02.py)

## 综合任务

另建一棵练习目录，在 `制度/` 与 `归档/` 中各放一份文件名相同的 `DEMO-001.txt`。让其中一份含坏字节，另一份含虚构限值。写一条测试，确认成功与失败记录各自带正确目录，并能通过 `root / source_relpath` 回到相应原件。

## 常见错误与排查

- `Path.relative_to()` 报错时，检查两端是否都已绝对化，以及候选路径是否在根目录中。
- 隐藏目录里的文件仍被发现时，检查是否修改了 `subdirs[:]`。仅给局部变量 `subdirs` 重新赋值无法影响遍历器。
- 正文开头出现 `\ufeff` 时，检查读取编码对 BOM 的处理。
- 一次失败后成功列表仍为空时，检查异常分支是否提前 `return`，以及 `try` 是否包住了整个循环。

## 面试问题

1. 为什么要同时有用于打开文件的绝对路径和用于记录的相对路径？
2. 两个目录中的文件规范化后路径相同，复制到不同文件系统时会遇到什么问题？
3. 怎样写一条测试证明第一个文件读取失败后仍会处理后续文件？

## 正式项目对照

- `inventory._scan()` 识别隐藏文件、符号链接和 Windows 重解析点，排除配置的盘点工作簿，并报告规范化后路径冲突。`inventory._fingerprint()` 检查原件仍在根目录内、是普通文件且计算哈希期间未变动。 [inventory.py · _scan / _fingerprint](../../../src/ingest/inventory.py#L242)
- `inventory.discover()` 将发现结果与 WorkBuddy 的 `File_Inventory`、文档覆盖配置及历史登记合并，返回 `SourceFile` 与 `Issue`。正式流程记录更多格式并由解析入口识别支持情况。 [inventory.py · discover](../../../src/ingest/inventory.py#L298) · [解析分发](../../../src/ingest/parsers/__init__.py#L14)
- 下一课会把候选文件变成带位置的正文块与表格块。 [第 03 课](03-formats.md)
