# 工业规程图片入库

## 从合成资料跑一遍

样例包含纯文本 Word、图文混排、纯图片 Word、表格内图片、重复的简化流程图，以及三种 PDF。图中数值仅供演练。以下命令从仓库根目录运行。推荐先用 `warn` 验证文件定位和原生文本发布。

macOS：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-ingestion.txt reportlab pytest
cp config/ingestion.multimodal.example.toml config/ingestion.multimodal.local.toml
python -m scripts.generate_multimodal_samples data/raw
python -m src.ingest plan --config config/ingestion.multimodal.local.toml
python -m src.ingest run --config config/ingestion.multimodal.local.toml
```

Windows PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-ingestion.txt reportlab pytest
Copy-Item config/ingestion.multimodal.example.toml config/ingestion.multimodal.local.toml
.\.venv\Scripts\python.exe -m scripts.generate_multimodal_samples data/raw
.\.venv\Scripts\python.exe -m src.ingest plan --config config/ingestion.multimodal.local.toml
.\.venv\Scripts\python.exe -m src.ingest run --config config/ingestion.multimodal.local.toml
```

生成器在碰到同名文件时会停止。请在独立的样例目录运行。配置示例只批准 `mixed.docx`，其余文件列为待批准。建议先看运行输出中的 `report_file`，再打开对应的 `processing_report.json`。首轮 `warn` 下应看到该 Word 的一条图片位置、`unprocessed_images = 1` 和 `api_calls = 0`。从 `data/ingestion/CURRENT` 读取快照编号，在对应目录的 `child_chunks.jsonl` 可看到原生正文以及 `metadata.content_incomplete = true`。

## 切换模式及批准一条图片

| 模式 | 工作方式 |
| --- | --- |
| `strict` | 未配置多模态时沿用旧行为。显式启用且选用本模式时，发现未处理图片会阻断发布。 |
| `warn` | 保留正常解析的文字及表格，标记内容不完整，记录未解析图片位置。 |
| `ocr` | 将可提取图片交给本机 Tesseract，低置信结果进入问题报告。 |
| `vlm` | 只提交识别出的图片及有限的相邻文字，校验模型返回的 JSON。 |
| `auto` | 先尝试已启用的 OCR。配置允许回退时，低置信、短结果或 OCR 不可用可交给 VLM。未经授权和判断不可靠的内容留待复核。 |

1. 运行本地 OCR 时，将 `mode` 改为 `ocr` 并开启 `[multimodal.ocr]` 的 `enabled`。macOS 可通过 `brew install tesseract tesseract-lang` 安装。Windows 可安装 Tesseract 并将程序所在目录加入 PATH，或者在 TOML 中给出 `binary` 的绝对路径。通过 `tesseract --list-langs` 检查 `chi_sim` 和 `eng`，仅做英语样例也可设置 `language = "eng"`。
2. 使用 VLM 时，选择 `vlm` 或显式启用 VLM 回退的 `auto`，开启 `[multimodal.vlm]` 的 `enabled`。在当前进程环境设置 `VLM_BASE_URL`（例如服务提供的 `/v1` 根路径）、`VLM_MODEL` 及服务需要时的 `VLM_API_KEY`。Bash 用 `export VLM_MODEL='服务返回的模型名'`，PowerShell 用 `$env:VLM_MODEL = '服务返回的模型名'`。端点按 `local`、`internal` 或 `external` 明确配置。`local` 只接受数字环回地址，`internal` 与 `external` 逐文件要求 `external_api_approved = true`，外部端点要求 HTTPS。入库批准只授权本地进入流程。
3. 初次处理时，报告含 `image_id`、原文坐标、识别路径和 `review_digest`。在输出内的 `multimodal/review/<review_digest>.json` 查看识别原文、不确定项及相邻说明。打开源 Word 的对应段落或表格格子，或 PDF 的对应页和区域，逐项核对设备连接、方向、数字、单位和比较符。复核文件包含业务正文，应保存在受控输出目录。
4. 确认后把这对值填入 `[multimodal.review.approved]`，再运行一次。图片载荷可命中缓存，已批准子块的 `content_type` 为 `image`。只要原件、识别结果或相关处理条件变化，就按新的摘要重新审核。图片是唯一正文时，批准前该文件会报空可发布正文，报告仍可用于审核。

需要追溯以后可能被替换的原件时，可启用现有的 `archive_originals`，并将归档和快照存放在同一受控输出目录。保留期和访问权限按企业原件管理要求配置。

## 配置参数

完整示例与默认策略可从如下文件复制。 [配置样例](../config/ingestion.multimodal.example.toml)

| 字段 | 配置含义 |
| --- | --- |
| `enabled`、`mode` | 多模态开关与模式。代码默认关闭并为 `strict`。示例显式选择 `warn`。 |
| `extract_images`、`pdf_resolution` | 是否读取和渲染图像数据，以及 PDF 渲染 DPI。关闭提取时保留可发现的位置。 |
| `max_image_dimension`、`max_images_per_run` | 识别前最大像素边长。预算分别限制新识别操作和实际 VLM 请求次数，重试也计入请求预算。 |
| `cache_enabled`、`failure_policy` | 控制逐图缓存。识别失败可为 warning 或 error，strict 和 warn 使用各自固定行为。 |
| `ocr.enabled`、`engine`、`language`、`binary`、`timeout` | 本地 OCR 开关、引擎、语言、可执行程序和秒级超时。 |
| `ocr.version`、`minimum_confidence` | 升级 OCR 引擎或语言包时填写新版本，避免复用旧转录。置信度范围为 0 到 1。 |
| `vlm.enabled`、`provider`、`endpoint_scope`、`model_version` | 模型开关、兼容接口、端点区分和模型修订号。同名模型更新时应更改修订号。 |
| `vlm.timeout`、`max_retries`、`concurrency` | 单次请求秒级超时、可重试错误的附加次数、单文件的并行工作数。 |
| `auto.min_ocr_chars`、`diagram_min_aspect_ratio`、`vlm_fallback` | 判断 OCR 文本是否足够的字符数，以及允许调用 VLM 的显式开关。启用回退后，正数宽高比阈值可把宽图直接交给 VLM。默认 0 关闭这条规则。 |
| `review.approved` | 图片编号到复核摘要的映射。所有图片文本都按此复核结果进入正式检索。 |

## 查看报告并排查

- 先确认文件的 `approval_status`，再看逐图状态、位置及错误码。DOCX 位置可含段落、表格、行列，PDF 含物理页和可获取的裁剪坐标。
- 总览含扫描与成功失败数、图片数、处理方式、逐图片缓存命中、未解析和待复核数、父子块数量、请求次数和耗时。发生请求且服务缺少 token 用量时，`total_tokens` 为 `null`，`known_tokens` 是已知部分。
- 重跑时区分整个文件跳过和逐图片缓存命中。后者以内容摘要、模型与端点、显式修订号、提示词版本、参数和相关上下文确定。未识别成功的结果会在下一次运行重试。远端授权每次使用图片结果前重新核验。
- 日志只记录运行状态及问题类型。默认忽略原件、输出目录和本地配置。自定义输出应放在项目外的受控路径，或者放在已忽略的输出目录中。

## 数据流与代码定位

```mermaid
flowchart TD
    A["获准原件 + TOML"] --> B["DOCX / PDF 解析"]
    B --> C["原生文字、表格"]
    B --> D["图片字节与原文定位"]
    D --> E["模式及授权检查"]
    E --> F["逐图缓存 / OCR / VLM"]
    F --> G["结构校验和本地复核"]
    G -->|摘要匹配| H["图片证据与父块关联"]
    G -->|待复核或失败| R["处理报告"]
    C --> I["父子切片与质量校验"]
    H --> I
    I --> J["正式快照 → BM25 / FAISS / RRF"]
```

建议重点理解模式、源位置、远端授权、复核摘要与 `CURRENT` 的关系。排查文件发布时，从 `pipeline._process()` 对照报告。排查图片处理时，从 `ImageProcessor` 区分权限、缓存、OCR 和 VLM。`vision.py` 的 HTTP 细节、DOCX XML 关系和 PDF 裁剪坐标按需阅读。 [编排](../src/ingest/pipeline.py) · [模式与缓存](../src/ingest/multimodal.py) · [模型适配器](../src/ingest/vision.py)

当前支持常见内嵌光栅图片。SmartArt、链接图片、部分矢量图和异常编码可能只能定位并报告。PDF 混排优先读取原生文本，并清除裁剪图里的原生字符区域以减少重复。复杂版式、隐藏文字层以及纯矢量流程图仍需要真件验证。逐图缓存避免全量重新请求，跨机器共享缓存与复核界面可作为后续优化。

测试在安装上述依赖后运行 `python -m pytest -q tests/ingestion`。模型路径采用 Mock 响应，生产检索的回归测试需要项目既有检索依赖。

本次在 Linux 上用真实 Tesseract 英文语言包处理了合成 DOCX 图片，得到 1 条待复核记录和 0 次 API 调用。中文语言包、真实业务原件和 Mac、Windows 原生执行留待现场核验。全仓测试中已有的评估、RRF 和报价失败可在基线复现。

## 文件清单

| 位置 | 职责 |
| --- | --- |
| `src/ingest/parsers/{__init__,word,pdf}.py` | 格式分派、图片提取、来源坐标和本地 OCR 输入 |
| `src/ingest/multimodal.py`、`src/ingest/vision.py` | 模式、授权、逐图缓存、复核、模型协议和输出校验 |
| `src/ingest/{config,models,normalize,pipeline,publish}.py` | TOML、图片数据模型、处理指纹、发布和报告 |
| `src/ingest/{chunking,validate}.py`、`src/loader.py` | 生成图片父子块并在发布和加载两处验证复核状态 |
| `config/ingestion.multimodal.example.toml`、`.gitignore` | 可复制示例和本地文件忽略规则 |
| `scripts/generate_multimodal_samples.py`、`tests/ingestion/test_multimodal.py` | 合成输入、故障与回归用例 |

### Word 文本框

Word 的原生文本框文字直接参与切片，沿用所在章节和正文段落位置。表格中的文字保留所在格子及格内段落编号。Word 兼容分支表示同一个文本框时只记录一次。分支内容冲突、没有可读文字或存在无法可靠保留的格式时，报告会给出 `docx_textbox_unreadable` 和 `text_box` 序号，供打开原件复核。启用 `warn` 时，这类问题标为警告，保留正常正文并设置 `content_incomplete = true`。严格模式仍会阻断。可读文本框继续受原有分块保护和长度校验约束。

保持现有 TOML 设置，再运行 `python -m src.ingest run --config config/ingestion.multimodal.local.toml`。DOCX 解析修订号会让之前的 DOCX 文档缓存自动失效。查看 `processing_report.json` 中的文本框位置，并在新快照的父子块中核对技术数值、单位与适用段落。
