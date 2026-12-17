# 毕业项目｜可重跑的管道与可回查的引用

完成第 12–14 课后，从毕业项目回看前面各课。第 01 课的元数据契约和第 12 课的批次编排原则体现在工程入口里。入口直接复用第 02、04–11、13、14 课的函数。第 04 课再调用第 03 课的四格式解析器。演练原件均为合成样本。 [capstone.py](capstone.py)

## 快速运行

在仓库根目录运行。该命令创建临时的输出目录，自动构建两次并检索一条 COD 证据，结束后移除临时输出。无需安装第三方库。

```console
python -m tutorials.ingestion.capstone demo
```

示例输出中的 ID 由代码计算。观察前两行，再检查子块的文件和行号。

```text
首次处理 2 份，重跑复用 2 份。
快照相同：True
C_… | 接收规程.txt | {'line_end': 3, 'line_start': 3}
常规接收的虚构指标：进水采样点 COD ≤ 120 mg/L，核对原样与记录编号。
```

## 亲手验证成功、改版和故障

在仓库根目录下执行以下命令。教学输入和输出分开，便于检查数据流及临时产物。

```console
python -c "from shutil import copytree; copytree('tutorials/ingestion/fixtures/capstone', 'demo-ingestion-raw')"
python -m tutorials.ingestion.capstone build demo-ingestion-raw demo-ingestion-out --registry demo-ingestion-raw/registry.json
python -m tutorials.ingestion.capstone search demo-ingestion-out "COD"
```

1. **重跑。** 再执行一次 `build`。核对 `processed=0` 和 `skipped=2`，对比输出中的快照 ID。查看 `demo-ingestion-out/CURRENT` 和对应快照的三份 JSONL。
2. **改版。** 只在复制出来的合成原件中，将接收规程里的演练数值由 `120` 改成 `125` 后再次构建。预期 `processed=1`、`skipped=1`。该规程维持业务文档 ID，字节哈希、内容版本和快照 ID 改变。用第 13 课的 `read_snapshot(root, snapshot_id=旧编号)` 读取上一代。
3. **注入失败。** 在原件副本目录增加一个空的 `空白.txt`，再构建。检查失败阶段和文件名。旧 `CURRENT` 应保持第 2 轮成功发布的版本。移走空白文件，运行应恢复成功。
4. **改变规则。** 用 `--rules-version v2` 重跑，观察所有受影响的文件重新处理。这个步骤只演示指纹失效。如果转换输出保持相同，快照 ID 可以保持相同。
5. **验证父子关系。** 打开第 1 条命中的子块，从 `metadata.parent_id` 到 `parent_chunks.jsonl` 查同版本父块，核对 `source_file` 和 `source`。
6. **构造父子断链。** 运行下面的测试。它先发布一个正确快照，再让处理阶段返回指向不存在的父块的子记录。预期问题代码是 `PARENT_LINK`，发布入口没有生成新快照，`CURRENT` 仍能读到第一次发布的 ID。这个故障发生在发布前，直接编辑已发布 JSONL 会触发第 13 课的文件校验。 [断链验收](tests/test_capstone.py)

```console
python -m unittest tutorials.ingestion.tests.test_capstone.CapstoneTests.test_broken_parent_link_blocks_publisher -v
```

## 可选的四格式演练

安装正式仓库解析依赖之后，再生成四份虚构格式样本。单页 PDF 用于验证成功路径。去掉 `--single-page-pdf` 会生成带无文本页的样本，可观察发布拦截。

```console
python -m pip install -r requirements-ingestion.txt
python -m tutorials.ingestion.fixtures.build_sources demo-ingestion-mixed --formats txt docx xlsx pdf --single-page-pdf
python -m tutorials.ingestion.capstone build demo-ingestion-mixed demo-ingestion-mixed-out
python -m tutorials.ingestion.examples.lesson_14 --root demo-ingestion-mixed-out --query "COD"
```

在 `child_chunks.jsonl` 查到的 XLSX 条目应带 Sheet、完整表头、单位和行范围，Word 表格条目可追到表号，PDF 条目可追到物理页。若装有第 14 课说明中的检索依赖，可在最后一个命令加 `--formal-local` 用本地测试向量复用 BM25、FAISS、RRF。

## 教学版的边界

- 范围是合成数据和单进程演练。用静态 JSON 路径登记表理解业务 ID；没有编号时从相对路径生成教学 ID。移动原件时可更新登记表并保留编号，正式版还维护已发现的身份注册项和改名候选。
- 普通文本保留解析块范围，按标题或段落生成子块。当前父块范围是一个解析块。规则显式将复杂场景留给正式版，例如 Word 续表和脚注关联、Excel 合并多级表头以及需要人工复核的 PDF 版面。
- 无文本 PDF 页和包含公式的 Excel 演练输入会报问题。正式版可以配置本地 OCR、绑定人工复核结果，或保留经过核验的公式缓存。详见 [项目导读](project-map.md)。
- 三份 JSONL 的教学格式与正式版有共同字段，正式加载还要求审批、业务有效期、完整来源清单及外部模型授权。教学路线使用第 14 课的转换方式，线上入口继续使用正式契约。

## 最终独立任务

用你自己写的模块替换毕业项目中的一个阶段，例如增加 Sheet 区域选择、实现规范化报告，或改进纯文本的章节合并。保留相同输入输出接口，并追加一个会失败的反例测试。向同伴说明该改动对结果质量、引用与重跑成本有什么影响。完成后更新 [学习进度检查清单](progress.md)。
