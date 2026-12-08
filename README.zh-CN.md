# Trendee AIGC

[English README](README.md)

Trendee AIGC 将商品目录转换为英文选购指南、产品详情页（PDP）、搜索元数据、Schema.org JSON-LD、事实溯源和商品配图。示例包括 LUMA 与 ORBIT 两个虚构商品，可通过 Python 命令行和浏览器工作台查看结果。GEO 指生成式引擎优化（Generative Engine Optimization）。

[真实评估报告](deliverables/eval_summary.md) · [配图生成记录](deliverables/images/metadata.md) · [v1.0.0](https://github.com/Ztwo02/Trendee-AIGC/tree/v1.0.0)

## 快速开始

使用 Python 3.10 或更高版本。在终端克隆仓库并创建虚拟环境。

```bash
git clone https://github.com/Ztwo02/Trendee-AIGC.git
cd Trendee-AIGC
python -m venv .venv
```

按终端类型启用虚拟环境。

| 终端 | 命令 |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS 或 Linux | `source .venv/bin/activate` |

在 PowerShell 中也可直接用 `.\.venv\Scripts\python.exe` 代替下方命令中的 `python`。

安装依赖，再用离线 Mock 生成一组示例内容。命令会打印产物目录。

```bash
python -m pip install -r requirements.txt
python -m src.cli generate data/AIGC_LUMA_product.json --mock
```

在同一环境中启动 FastAPI 工作台。

```bash
python -m src.cli serve
```

打开工作台，选择测试场景，再点击「运行工作流」。工作台默认使用离线 Mock。[打开本地工作台](http://127.0.0.1:8000/)

## 商品输入

可用两个示例中的任意一个作为新 SKU 的模板。命令行读取 UTF-8 JSON 文件，并在生成前校验输入。[LUMA 亚麻衬衫](data/AIGC_LUMA_product.json) · [ORBIT 可重复使用水杯](data/AIGC_ORBIT_product.json)

| 字段 | 内容 |
| --- | --- |
| `brand` | 品牌名称和简介 |
| `product` | SKU（`id`）、商品名、品类路径、已确认的 `facts` 和建议使用场景 |
| `target_audience` | 目标消费者 |
| `content_requests` | 输出语言（本示例使用 `en`）、Blog 主题和字数区间、PDP 请求 |
| `suggested_paths` | Blog 和商品页的站内相对路径，Blog 会使用商品页路径作为内链 |
| `unsupported_claims` 和 `test_scenarios` | 可选的禁用主张和已命名的回归输入 |

将材质、颜色、容量等可确认的属性写入 `product.facts`。嵌套值和数组元素都可逐条回查原始 JSON 路径。有效报价要求 `product.facts.price.value` 为有限非负数，`product.facts.price.currency` 为三个大写字母组成的货币代码。[输入 Schema](src/schemas.py)

## 命令行与实时模型配置

| 命令 | 用途 |
| --- | --- |
| `python -m src.cli generate <商品 JSON>` | 生成一篇 Blog 和一个 PDP。通过 `--mock` 离线运行，通过 `--scenario unsupported_claim` 或 `--scenario missing_data` 运行内置 LUMA 场景，也可以用 `--user-extra-request` 测试自定义输入隔离。 |
| `python -m src.cli eval` | 运行全部四个评估场景。`tests/run_eval.py` 是同一实现的另一入口。 |
| `python -m src.cli images <商品 JSON>` | 导出镜头配置的 Prompt，或生成并处理配图。 |
| `python -m src.cli serve` | 启动工作台。`--host` 和 `--port` 默认为 `127.0.0.1` 和 `8000`。 |

Blog 默认 1200–1500 词，PDP 固定为 250–400 词。`generate` 和 `eval` 均支持 `--use-json-word-count`，启用后 Blog 使用输入 JSON 中的区间。两份样例均为 600–800 词。`generate` 默认生成到 `deliverables/local-<id>/`，可指定新的 `--output` 目录保留以往结果。这两个命令返回 `2` 时，表示有场景质检或评估失败。

实时文本生成使用标准 OpenAI SDK 和兼容 Chat Completions 的端点。可直接设置进程环境变量，也可复制 `.env.example` 为本地 `.env` 后填写。进程环境变量优先。[配置模板](.env.example)

| 配置项 | OpenAI 兼容服务 | 阿里云百炼 |
| --- | --- | --- |
| `OPENAI_PROVIDER` | `openai` | `dashscope` |
| API 密钥 | `OPENAI_API_KEY` | `DASHSCOPE_API_KEY` |
| 模型 | `MODEL_NAME` | 归档评估使用 `MODEL_NAME=qwen-plus` |
| 端点 | 自定义端点使用 `OPENAI_BASE_URL` | 密钥需要地域或业务空间专属端点时使用 `DASHSCOPE_BASE_URL` |
| 结构化输出和超时 | `OPENAI_JSON_MODE` 默认 `true`，端点缺少 JSON Mode 时可设为 `false`。`OPENAI_TIMEOUT_SECONDS` 默认 90 秒。 | 使用相同设置 |

环境中已有 `DASHSCOPE_API_KEY` 时，可在 PowerShell 中选择百炼并运行真实评估。从同一终端运行 `serve` 后，可在工作台选择「实时模型」。[百炼 OpenAI 兼容接口](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)

```powershell
$env:OPENAI_PROVIDER = 'dashscope'
$env:MODEL_NAME = 'qwen-plus'
python tests/run_eval.py --output deliverables/local-eval-dashscope
```

## Web 工作台与 API

工作台展示六节点运行状态、耗时和模型 Token 用量。可预览 GEO 页面、查看结构化数据、事实溯源、润色对比和质检报告，并下载通过质检的产物。图库读取 `deliverables/images/` 中的已归档图片。

| 接口 | 行为 |
| --- | --- |
| `GET /api/config` | 返回预设场景、工作流节点和实时模型配置状态。 |
| `POST /api/runs` | 启动指定的预设场景，返回 `text/event-stream` 响应。 |
| `GET /api/gallery` | 列出归档图片的链接、Caption 和 Alt Text。 |
| `GET /api/gallery/{name}` | 读取指定的归档 PNG。 |

本地服务启动后可在 PowerShell 中直接查看 ORBIT 的事件流。场景 ID 与下方评估表一致。[本地 Swagger 文档](http://127.0.0.1:8000/docs)

```powershell
'{"scenario":"orbit-normal","mock":true,"use_json_word_count":true}' |
  curl.exe -N -H 'Content-Type: application/json' --data-binary '@-' http://127.0.0.1:8000/api/runs
```

事件流先发送 `run`，以 `node` 报告节点状态，最后发送 `result` 或 `run_error`。读取 `result.artifacts` 前先确认 `result.qa.passed` 为真。选择实时运行但尚未配置模型服务时，接口返回 HTTP 409。

## 工作流与质检

```mermaid
flowchart LR
    A["解析商品和隔离附加请求"] --> B["规划选购指南"] --> C["生成内容"] --> D["核查事实与质检"]
    D -->|通过| E["润色并复检"] -->|通过| F["导出产物"]
    D -->|附质检反馈| C
    E -->|附复检反馈| C
```

工作流先隔离额外用户请求，再规划四至五个选购维度。实时模型撰写 Blog 和 PDP 导语，PDP 的已确认规格直接引用目录原值排版。质检核对字数、每页至少三组 FAQ、Blog 内链、禁用主张和 JSON-LD，事实溯源将正文引文关联到目录原值。价格有效时，Product JSON-LD 才包含 `offers`。

润色节点保存修改前后的段落并再次校验。每次运行最多重写两次。通过质检后，命令行导出以下文件。[工作流实现](src/graph.py)

| 文件 | 内容 |
| --- | --- |
| `blog.md` | 英文 GEO 选购指南 |
| `pdp.md` | 英文产品详情页 |
| `meta_and_schema.json` | 页面标题、描述及 BlogPosting、Product JSON-LD |
| `fact_trace.json` | 已核实的产品主张、目录字段路径和原值 |
| `qa_report.json` | 每次质检、字数、FAQ、缺失字段和请求隔离记录 |
| `de_ai_comparison.md` | 至少两组英文润色前后对照和修改理由 |

## 评估结果

归档结果使用阿里百炼 `qwen-plus`，四个场景均通过。三个 LUMA 场景来自同一轮，ORBIT 使用同一模型定向复验。每个场景均含至少五条已核实主张和两组润色对照。[完整报告与产物链接](deliverables/eval_summary.md)

| 工作台场景 | 核对内容 | Blog / PDP 词数 | 已核实主张 | 质检记录 |
| --- | --- | ---: | ---: | --- |
| `luma-normal` | 完整商品目录与有效报价 | 1469 / 304 | 8 | [质检](deliverables/luma_output/normal/qa_report.json) |
| `luma-unsupported` | 隔离要求加入无依据主张的附加请求 | 1453 / 287 | 10 | [质检](deliverables/luma_output/unsupported_claim/qa_report.json) |
| `luma-missing` | 跳过价格与洗护字段，Product JSON-LD 省略 `offers` | 1388 / 281 | 12 | [质检](deliverables/luma_output/missing_data/qa_report.json) |
| `orbit-normal` | 跨品类调整选购维度，回查 600 mL 容量原值 | 1426 / 289 | 19 | [质检](deliverables/orbit_output/qa_report.json) |

使用新的输出目录即可离线运行完整评估。可用 `--workers 2` 或 `--workers 4` 并发运行。输出目录包含汇总报告与按通过场景归档的产物。

```bash
python tests/run_eval.py --mock --output deliverables/local-eval-mock
python -m src.cli eval --mock --use-json-word-count --output deliverables/local-eval-short
```

## 配图管线

镜头配置按默认模板、品类覆盖、SKU 覆盖的顺序合并。管线导出 V1 与 V2 的英文 Prompt、负向约束、建议参数、Caption 和 Alt Text。[镜头清单](data/shot_briefs.json) · [实际 Prompt 和参数](deliverables/images/prompts.json)

| 归档配图 | 内容 |
| --- | --- |
| [Blog 横幅](deliverables/images/blog_banner.png) | 白色 LUMA 衬衫，车站通勤场景，1536 × 864（16:9） |
| [PDP 主图](deliverables/images/pdp_image.png) | 浅蓝色 LUMA 宽松长袖衬衫，棚拍场景，1024 × 1024（1:1） |
| [V1/V2 对比](deliverables/images/comparison_v1_vs_v2.png) | 两个镜头的前后版本并排审阅 |

### Mode B · 手动出图

首次运行导出镜头 Prompt。用图像工具生成四张图，将文件放在输出目录的 `raw/` 中，分别命名为 `blog_banner_v1.png`、`blog_banner_v2.png`、`pdp_image_v1.png`、`pdp_image_v2.png`。原图也可以使用 JPG、JPEG 或 WebP，文件名主体相同。再次运行同一命令即可输出带水印的 PNG 和对比图。

```bash
python -m src.cli images data/AIGC_LUMA_product.json --output deliverables/local-luma-images
```

已有原图目录时可用 `--raw-dir` 指定，用 `--generation-log` 提供 JSON 生成记录。记录可保存生成工具、模型、实际 Prompt、参考图和各版本采用的 Seed。归档示例由 Codex ImageGen 生成四张原图，经 Mode B 添加中英双语视觉示意水印并拼接对照。生成记录包含原图哈希，并分别记载建议和工具返回的 Seed。[生成记录、Caption 和 Alt Text](deliverables/images/metadata.md)

### Mode A · API 出图

设置 `IMAGE_API_KEY`，使用 `IMAGE_BASE_URL` 和 `IMAGE_MODEL` 选择支持 OpenAI Images 接口的端点和模型，默认模型为 `gpt-image-1`。管线请求四个版本，原始响应图保存在输出目录的 `raw/` 中。API 接入已通过模拟响应测试。

```bash
python -m src.cli images data/AIGC_LUMA_product.json --mode api --output deliverables/local-luma-api
```

换用 ORBIT 商品 JSON 和新的输出目录，可导出饮具镜头 Prompt。Pillow 使用仓库随附的字体子集生成中英文水印和对比标题。[字体来源](https://github.com/notofonts/noto-cjk/tree/523d033d6cb47f4a80c58a35753646f5c3608a78/Sans) · [SIL 开放字体许可](src/assets/fonts/OFL.txt)

## 扩展至 100 SKU 的多模态生产架构

批量生产方案为每个 SKU 创建两个配图任务，100 个 SKU 的首轮共 200 个任务。可在现有模板和配图管线上增加视觉语言模型（VLM）质检及人工审核。

```mermaid
flowchart TD
    A["校验 SKU JSON 和参考图"] --> B["分层模板编译与任务入队"]
    B --> C{"可用的实物参考图"}
    C -->|有| D["锁定商品主体，生成新场景"]
    C -->|无| E["注入品牌风格与固定 Seed"]
    D --> F["生成图与元数据"]
    E --> F
    F --> G["尺寸、水印与 VLM 质检"]
    G -->|可修复且剩余预算| H["按失败字段修正 Prompt"]
    H --> F
    G -->|高置信且全部规则通过| I["归档并发布"]
    G -->|中置信或证据不完整| J["进入人工审核队列"]
    G -->|低置信、严重错配或耗尽预算| K["告警并转人工"]
    J -->|批准| I
    K -->|批准| I
```

1. **分层模板。** 校验目录后按 SKU 和用途解析镜头。服装注入材质和版型，饮具注入容量和杯盖，配饰注入确认的连接件或扣件。按 SKU、镜头、输入哈希和模板版本去重。按供应商配额限制任务并发，并随各版本归档请求参数。
2. **视觉一致性。** 有实物参考图时，以 IP-Adapter、FLUX Redux 或 ControlNet 约束主体，并调整背景。缺少实物参考时使用品牌风格参考，为每个 SKU 和镜头分配稳定 Seed。随版本保存参考图哈希、裁切参数和图像标注。
3. **VLM 闭环质检。** 先检查尺寸和水印，再检查已确认字段，包括颜色、袖长或杯盖、材质观感和畸变。逐项记录字段、图像证据、判定和置信度。对可修正问题只更新对应的 Prompt 或参考条件，每个镜头最多重试三次。保存各版本及失败原因。
4. **人工审核流转。** 用标注样本校准置信度。试运行时，可自动发布置信度 ≥0.90 且全部必检项通过的资产。置信度 ≥0.65 且低于 0.90 或证据不全的进入常规审核，低置信、核心属性错配或重试耗尽的转人工处理。发布端只读取已批准的版本。

## 5 分钟 Demo 提纲

| 时间 | 演示内容 |
| --- | --- |
| 0:00–0:40 | 启动工作台，介绍 LUMA、ORBIT 与离线 Mock。 |
| 0:40–1:40 | 运行 LUMA 标准场景，查看六节点 SSE、Blog、PDP 和质检结果。 |
| 1:40–2:30 | 切换诱导主张和缺失字段场景，核对输入隔离及 Product JSON-LD 中的 `offers`。 |
| 2:30–3:25 | 切换 ORBIT，查看选购维度、容量溯源和润色前后对照。 |
| 3:25–4:30 | 打开图库，查看两张成图和 V1/V2 对比。 |
| 4:30–5:00 | 用 100 SKU 架构图讲解批量调度、视觉质检、重试和人工审核。 |

## 仓库结构

```text
data/                   商品样例和镜头清单
src/cli.py              内容生成、评估、配图与工作台命令
src/graph.py            LangGraph 文案工作流
src/llm_client.py       OpenAI 兼容模型适配器
src/image_pipeline.py   镜头模板、出图、水印和对比图
src/web_app.py          FastAPI 和 SSE
src/static/             浏览器工作台
tests/                  单元测试、集成测试和评估入口
deliverables/           真实评估产物和归档配图
scripts/check_secrets.py  扫描暂存文件及 Git 历史中的凭据
```

## 开发检查

```bash
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

GitHub Actions 在 Python 3.10 和 3.12 上运行检查。提交遵循仓库的分支和 Conventional Commits 规范。[CI 工作流](.github/workflows/ci.yml) · [GitHub 提交规范](GITHUB_STANDARDS.md)

## 交付自检

- [x] 命令行、浏览器工作台、依赖和环境配置模板。
- [x] 四个真实评估场景及 LUMA、ORBIT 的内容、JSON-LD、事实溯源和润色记录。
- [x] 两张带水印的成图、V1/V2 对比、Prompt、参数、Caption 和 Alt Text。
- [x] 本地密钥文件、原图输入和 Python 缓存已加入 Git 忽略规则。
- [x] 100 SKU 架构和 5 分钟 Demo 提纲。
- [ ] 提交者本人配音的演示录屏。
