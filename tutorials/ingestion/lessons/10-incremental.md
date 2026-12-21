# 第 10 课 · 判断一份文档是否需要重新处理

## 企业问题与本课目标

青禾一号厂定期提交虚构规程。原件未改时，重新解析表格会浪费时间。厂区、来源或切片参数变化时，旧产物又可能需要更新。本课的目标是**为一次文档处理建立可重复的指纹，据此判断能否复用缓存**。

先完成第 09 课，熟悉文件字节的 SHA-256。会用字典、JSON、`Path` 和数据比较即可。本课只用标准库。

- **A级 · 理解、修改和调试**　能判断文件、元数据和规则有哪些变化会触发重跑。
- **B级 · 理解设计并能阅读和调用**　能区分原件哈希、处理指纹和产物校验和。
- **C级 · 了解即可**　知道临时文件和同文件系统替换怎样降低读到半成品的概率，第 13 课会练习发布。

## 跟着数据走

批量更新污水厂规程时，未变化的解析产物可复用，但厂区标签或解析规则变了就需要重跑。[examples/lesson_10.py](../examples/lesson_10.py) 的 `demo_inputs()` 返回一份虚构正文的摘要和字典元数据。入口把它们与 `v1` 一起交给 `processing_key()`，以指纹作文件名查询临时缓存。三次运行的参数是 `v1 → v1 → v2`，终端依次显示 `重新处理 → 命中缓存 → 重新处理`。毕业项目则缓存已校验的文档、父块和子块。 [毕业项目处理循环](../capstone.py#L107)

在仓库根目录运行 `python -m tutorials.ingestion.examples.lesson_10`。

## 输入、字段与预期输出

`demo_inputs()` 使用 UTF-8 对虚构正文 `教学示例：青禾一号厂 COD ≤ 120 mg/L。` 编码，然后得到以下输入。限值仅供编程练习。

| 字段 | 示例值与契约 |
| --- | --- |
| `file_hash` | 正文字节的 SHA-256，64 位十六进制字符串 |
| `metadata` | `{"doc_id": "DEMO-01", "source_relpath": "教学规程.txt"}`，包含会影响产物的元数据 |
| `rules_version` | `"v1"`，代表当前解析或切片规则 |
| `cache_dir` | 本地缓存目录的 `Path` 对象 |
| `force` | 布尔值，默认 `False`，求得普通预检决策 |

`processing_key(file_hash, metadata, rules_version)` 返回 64 位十六进制指纹。上表在 `v1` 下的指纹是 `e41c605a93b7e22c923ac40c6bb172287976a9d61ca828a2c863c1ebcd822360`。它既是文件名中的键，也是下面缓存记录中的 `key` 值。

| 缓存 JSON 字段 | 含义 |
| --- | --- |
| `key` | 本次处理指纹，对应 `<key>.json` |
| `payload_sha256` | 对产物使用固定 JSON 编码再做 SHA-256，供读取时校验 |
| `payload` | 已完成的产物字典，例如 `{"page_content": "教学示例：青禾一号厂 COD ≤ 120 mg/L。"}` |

`read_cache()` 返回完整的 `payload`，未找到或内容校验失败则返回 `None`。独立练习 `cache_action()` 只返回「重新处理」或「复用缓存」。找到当前指纹的有效载荷且 `force=False` 时复用，其余情况重跑。`{}` 可以是有效载荷，判断未命中用 `is None`。

## 从最小实现到完整示例

1. **观察字典顺序。** 两次录入相同事实时，键的排列顺序可能不同。统一键顺序后，参与哈希的字节保持一致。

   ```python
   import json

   first = {"doc_id": "DEMO-01", "source_relpath": "教学规程.txt"}
   second = {"source_relpath": "教学规程.txt", "doc_id": "DEMO-01"}
   print(json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True))  # True
   ```

2. **给输入与规则做指纹。** 对固定 JSON 编码求 SHA-256，原件、相关元数据或规则任一变化，就用新的键查缓存。避免把运行时间放进键，否则每次启动都会生成新指纹。原件哈希回答字节是否变化，处理指纹回答同一产物能否复用。
3. **保存并重新读取。** `write_cache()` 先写临时文件，关闭后再替换目标；`read_cache()` 复核键和产物校验和。一个命令里运行三轮，一直使用同一个临时目录和同一份输入，第三轮把规则改为 `v2`。 [示例源码](../examples/lesson_10.py)

   ```console
   python -m tutorials.ingestion.examples.lesson_10
   ```

   ```text
   v1 重新处理
   v1 命中缓存
   v2 重新处理
   ```

4. **在同一次会话里破坏缓存。** 上面的命令退出时会清理目录。把下面的代码另存为一段临时实验，在目录存续时写坏缓存，再读取。两次输出依次是 `True` 和 `True`。

   ```python
   from pathlib import Path
   from tempfile import TemporaryDirectory

   from tutorials.ingestion.examples.lesson_10 import demo_inputs, processing_key, read_cache, write_cache

   file_hash, metadata = demo_inputs()
   key = processing_key(file_hash, metadata, "v1")
   with TemporaryDirectory() as directory:
       cache = Path(directory)
       write_cache(cache, key, {"page_content": "演练正文"})
       print(read_cache(cache, key) == {"page_content": "演练正文"})
       (cache / f"{key}.json").write_bytes(b"{")
       print(read_cache(cache, key) is None)
   ```

## 独立练习

编辑 [exercises/lesson_10.py](../exercises/lesson_10.py) 的 `cache_action()`。自测先用 `demo_inputs()` 组装参数，再把空对象 `{}` 写成有效缓存。存在有效空载荷时应返回 `复用缓存`。指纹变化或强制重跑时应返回 `重新处理`。若空对象被误判成未命中，检查是否明确比较 `None`。

补全 `cache_action(cache_dir, file_hash, metadata, rules_version, *, force=False)`。强制重跑优先，此时直接返回「重新处理」。普通预检先算指纹，再读缓存。文件缺失、内容损坏、规则更新或元数据更新都返回「重新处理」；成功读取，包括读取到 `{}`，则返回「复用缓存」。预检只读，目录和文件内容交给后续处理阶段管理。 [练习模板](../exercises/lesson_10.py)

## 测试与验收

| 测试组 | 怎样观察 | 企业工程理由 |
| --- | --- | --- |
| 指纹一致性 | 调换字典键顺序，或分别改文件哈希、元数据、规则。比较所得指纹。 | 识别应该复用和应该重跑的变化。 |
| 缓存完整性 | 写入空对象，挪用另一键的条目，再写坏正文或 JSON。 | 避免丢失合法空值，防止错用损坏产物。 |
| 强制和只读预检 | 强制模式拦截缓存读取，比较预检前后的文件列表和字节。 | 让用户可以重跑单份文件，预检也不会改动已验证产物。 |

第一条命令检查你自己的实现。模板未补全会报 `NotImplementedError`，完成后输出 `第 10 课练习通过`。第二条命令用同一组验收案例检查参考实现，并测试缓存读写。 [测试代码](../tests/test_lessons_10_11.py)

```console
python -m tutorials.ingestion.exercises.lesson_10
python -m unittest tutorials.ingestion.tests.test_lessons_10_11.IncrementalTests -v
```

完成后再查看参考答案。运行 `python -m tutorials.ingestion.solutions.lesson_10` 会依次输出「重新处理」「复用缓存」「重新处理」。 [参考答案](../solutions/lesson_10.py)

## 综合任务

在一次临时实验中缓存两份虚构规程，再只修改其中一份的 `source_relpath`。运行预检后，变更文件应返回「重新处理」，另一份应返回「复用缓存」。记录变更文件的前后指纹，确认它的 `file_hash` 保持相同。最后说明重跑产生相同语料时，发布快照为何仍可能保持相同。 [毕业项目版本演练](../capstone.md)

## 常见错误与排查

- 相同资料每次都重跑时，检查运行时间、临时路径或不稳定的序列化顺序。
- 改切片规则仍命中时，检查输入键是否包含生效的规则或配置。
- 缓存存在却没有命中时，核对键值、JSON 是否完整和载荷校验和。
- 如果空字典被误判为未命中，将布尔值判断改成检查 `None`。

## 面试问题

1. 为什么只用原件 SHA-256 当缓存键，可能错误复用切片？举一个原件没改的例子。
2. 已配置了处理指纹，为什么还要给缓存载荷做校验？
3. 修改规则后需要重跑全部受影响文件。怎样判断发布的语料是否真的变化？

## 正式项目对照

- `normalize_source()` 把 `file_hash`、来源、审批状态等写入元数据。`_parser_profile()` 与 `_processing_key()` 汇入管道版本、解析配置及解析库版本、PDF OCR 配置、切片配置和旧编号映射。教学版把规则简化为一个明确更新的版本串。 [normalize.py](../../../src/ingest/normalize.py#L33) · [pipeline.py](../../../src/ingest/pipeline.py#L60)
- `read_cached()` 检查载荷校验和和 `document`、`parents`、`children`、`issues` 键。正式写入过程还包含落盘与替换重试，`_handle_source()` 在授权和有效期检查后选择复用、处理或强制重跑。 [publish.py](../../../src/ingest/publish.py#L182) · [pipeline.py](../../../src/ingest/pipeline.py#L151)
- 教学毕业项目在 `build()` 内直接复用本课三个接口。缓存未命中时先做单文件校验，再写成功缓存。下一课练习如何判断结果是否合格。 [capstone.py](../capstone.py#L106) · [第 11 课](11-quality.md)
