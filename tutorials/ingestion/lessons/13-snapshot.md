# 第 13 课 · 发布不可变知识快照

## 企业问题

青禾一号厂的虚构接收标准从旧版 `COD ≤ 150 mg/L` 更新到新版 `COD ≤ 120 mg/L`。如果索引器在更新至一半时读到新子块和旧父块，检索结果可能引用过期的上下文。发布流程需要让一批文档、父块和子块一起可见，也要能按历史版本复查当时的证据。

## 前置与掌握层次

前置知识是 JSON、JSONL 和第 8–12 课的父子关系、SHA-256 及批次校验。

- **必须独立掌握**：区分业务版本、处理尝试和可检索的语料版本，能预测发布中断时读者会看到哪一代。
- **能够理解和修改**：给产物计算 SHA-256，按顺序写完整产物，再原子切换 `CURRENT`。
- **仅需了解**：不同文件系统上的断电持久性和跨机器发布，由实际部署要求决定。

## 技术原理

| 标识 | 表达的内容 | 示例 |
| --- | --- | --- |
| `doc_id` | 一份逻辑文件的业务身份 | `DEMO-001` |
| `version` | 业务文件的版次，由元数据提供 | `v2` |
| `file_hash` | 原始文件字节的 SHA-256 | 同一业务版次中的源文件变更也会产生新哈希 |
| `snapshot_id` | 整批已发布语料的内容摘要 | 三个 JSONL 文件的 SHA-256、行数和清单模式版本决定它 |
| `run_id` | 正式流程的一次执行记录 | 一次无变化运行仍可生成一份运行报告 |

发布包含三步。

1. 在输出根目录的临时目录写好三个 UTF-8 JSONL。为固定字段排序，为每行写一个换行符，再按原始字节计算 SHA-256。
2. 写入包含校验和与行数的 `manifest.json`，把完整目录移到 `snapshots/<snapshot_id>/`。同一 ID 已存在时校验并复用。
3. 写一个临时指针文件并关闭，用同一文件系统上的 `os.replace` 替换 `CURRENT`。读取方只读取一次指针，固定该 ID 后从同一目录校验和装载。

```text
教学输出目录/
├── CURRENT                           # 当前 snapshot_id，ASCII
└── snapshots/
    └── <snapshot_id>/
        ├── documents.jsonl
        ├── parent_chunks.jsonl
        ├── child_chunks.jsonl
        └── manifest.json
```

目录已提交但还没有切换指针时，旧快照继续可读，下次发布可校验并复用已写好的新目录。教学写入函数刷新了文件内容。原子替换约束读者可见的切换点，断电后的目录持久性仍受文件系统和挂载方式影响。快照哈希用于校验内容完整性，签名和文件访问权限属于部署边界。

## 最小示例

从仓库根目录使用 Python 3.11 或更高版本运行，默认产物放在临时目录。显式指定 `--root` 可保留产物供下一章读取。

```bash
python -m tutorials.ingestion.examples.lesson_13
python -m tutorials.ingestion.examples.lesson_13 --root tutorials/ingestion/.work/lesson_13
```

调用方先运行质量校验，再把文档行、父块行和子块行交给发布函数。教学代码把三个小文件放在内存中计算清单。真实业务数据规模增大后，可以边写边计算摘要。[完整示例](../examples/lesson_13.py)

```python
from pathlib import Path
from tutorials.ingestion.examples.lesson_13 import demo_rows, publish_snapshot, read_snapshot

root = Path("tutorials/ingestion/.work/lesson_13")
old_id = publish_snapshot(root, *demo_rows(1))
publish_snapshot(root, *demo_rows(2))
previous = read_snapshot(root, old_id)
current = read_snapshot(root)
```

## 输入、输出及执行结果

`publish_snapshot` 输入上游给出的三组字典。每条子块包含 `page_content` 与 `metadata`，本例通过 `metadata.parent_id` 回连父块。输出为 64 个十六进制字符组成的 `snapshot_id`。读取函数返回 `snapshot_id`、`documents`、`parents`、`children`。省略 ID 时读取 `CURRENT`。

```text
旧版证据 青禾一号厂 COD ≤ 150 mg/L。
当前证据 青禾一号厂 COD ≤ 120 mg/L。
相同输入复用快照 True
```

## 分步骤练习

1. 运行示例并打开 `CURRENT` 与对应清单。数出每个 JSONL 的行数，对照清单中的 `records`。
2. 补全 `compare_first_child`。先按 ID 读取旧快照，再按指针读取当前快照，返回两个 ID 和两段证据文本。
3. 对当前快照的临时副本将 `120` 改成 `999`，复用原清单读取。记录失败文件名，然后在原教学目录重跑示例对照。

[练习骨架](../exercises/lesson_13.py) · [参考解答](../solutions/lesson_13.py)

## 独立任务

为同一虚构文档制作 `v3`，只修改一条来源章节说明。记录修改前后的 `snapshot_id` 和保持稳定的 `doc_id`。用 `unittest.mock` 让 `os.replace` 在更新指针时抛出异常，检查上一批快照依然可读，并说明重跑会用哪个目录。

## 常见错误与排查

| 现象 | 检查项 |
| --- | --- |
| 同一输入总产生新 ID | 查字段顺序、换行、行排序和临时运行时间是否进入内容。示例固定字典键顺序，调用方应提供确定的记录顺序。 |
| JSON 文本看起来相同但校验失败 | 用二进制模式对照 SHA-256，重点检查编辑器转换的换行和 BOM。 |
| 读取时显示目录或清单不匹配 | 检查指针格式及路径，确认只读取一次指针和同一 ID 下的文件。 |
| 替换指针时 Windows 返回权限错误 | 检查是否有应用占用文件或有并行写入，确认临时文件句柄已关闭。 |

## 验收

- 重发相同数据得到相同 ID。
- 修改当前文档文本后生成新 ID，旧快照仍可按原 ID 读取。
- 破坏任一个产物的字节会导致校验失败。
- 模拟指针更新失败时，`CURRENT` 仍指向上一份完整产物。

```bash
python -m unittest tutorials.ingestion.tests.test_lessons_13_14.SnapshotTests
```

## 正式项目文件、函数与设计

- `canonical_json`、`digest` 和 `publish_snapshot` 定义正式快照及其清单。正式写入逐行刷新 JSONL，使用 `_install` 对 Windows 的短暂 `PermissionError` 做有限重试，`writer_lock` 串行化同一根目录的运行。`verified_snapshot` 检查清单和产物，`archive_original` 在配置开启时保留源文件副本。[src/ingest/publish.py](../../../src/ingest/publish.py)
- `run` 与 `_process_run` 在整批校验通过后才发布快照，运行报告写到 `runs/<run_id>/processing_report.json`。撤回、到期或外部模型授权变化可用 `SERVING_BLOCKED` 暂停提供旧证据。业务版本和生效日由上游元数据提供。[src/ingest/pipeline.py](../../../src/ingest/pipeline.py)
- `load_ingestion_snapshot` 和 `SnapshotDocuments.assert_current` 在检索端校验固定的语料，并在当前指针切换或快照失效时要求重新加载。教学读取器可按历史 ID 查看证据，正式运行还要执行状态与授权检查。[src/loader.py](../../../src/loader.py)

## 面试题

1. 两次运行得到同一个 `snapshot_id`，它们的 `run_id` 可以不同吗？解释两个标识分别记录了什么。
2. 写完新目录后进程退出，重启前读者会看到哪版？指出唯一的可见性切换点。
3. 为什么相同的业务 `version` 仍可能得到不同快照？举一个原始文件不变但检索产物变化的例子。
