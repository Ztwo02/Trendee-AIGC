# Trendee AIGC

从产品 JSON 生成英文 GEO 选购指南、产品详情页（PDP）、Meta、Schema.org JSON-LD、事实溯源和商品配图。仓库包含 LUMA 和 ORBIT 两个虚构商品的官方样例，并提供离线 Mock、命令行和 FastAPI 工作台。

## 快速开始

使用 Python 3.10 或更高版本。以下命令从仓库根目录执行。

```shell
python -m venv .venv
```

Windows PowerShell 使用 `.venv\Scripts\Activate.ps1`，macOS/Linux 使用 `source .venv/bin/activate`。启用环境后安装依赖并运行。

```shell
python -m pip install -r requirements.txt
python -m src.cli generate data/AIGC_LUMA_product.json --mock
python -m src.cli serve
```

在 [GEO 工作台](http://127.0.0.1:8000/) 中选择示例并运行。可以查看实时节点状态、阶段耗时、用量、英文页面、JSON-LD、事实溯源、润色对比和质检报告，并下载通过质检的文件。默认以离线 Mock 运行。[Swagger 接口文档](http://127.0.0.1:8000/docs)

## 命令行

```shell
python -m src.cli generate data/AIGC_ORBIT_product.json --mock --use-json-word-count
python -m src.cli generate data/AIGC_LUMA_product.json --mock --scenario unsupported_claim
python -m src.cli generate data/AIGC_LUMA_product.json --mock --scenario missing_data
```

- Blog 默认 1200–1500 词。`--use-json-word-count` 读取输入 JSON 的区间，两份样例均为 600–800 词。PDP 始终为 250–400 词。
- 默认输出到新的 `deliverables/local-<id>/`。用 `--output <目录>` 指定新的目录，重复运行时可保留之前的结果。
- `unsupported_claim` 使用样例中的附加请求来验证隔离。`missing_data` 在运行前去掉价格和洗护字段。`--user-extra-request <文本>` 可测试自定义附加请求。

实时模型需要本地 `.env`。从 `.env.example` 复制后填写 `OPENAI_API_KEY`、`MODEL_NAME`，并按服务商设置 `OPENAI_BASE_URL`。支持 OpenAI 兼容 Chat Completions 端点。没有 JSON Mode 的端点可设置 `OPENAI_JSON_MODE=false`。命令行使用实时模型时省略 `--mock`，工作台中选择「实时模型」。

## 工作流与质检

```mermaid
flowchart LR
    A["解析与隔离"] --> B["规划大纲"] --> C["生成内容"] --> D["核查与质检"]
    D -->|通过| E["润色并复检"] -->|通过| F["导出"]
    D -->|附质检反馈| C
    E -->|附复检反馈| C
```

商品属性以动态 JSON 路径传给模型。实时模型撰写 Blog 和 PDP 导语，PDP 的已确认规格由程序引用目录原值排版。生成后检查字数、FAQ、内链、黑名单和 JSON-LD，并复核模型正文中的具体产品主张。产品仅在价格数值和货币齐全时包含 `offers`。润色后复检数字和引用。生成最多重写两次，通过后导出以下六个文件。

| 文件 | 内容 |
| --- | --- |
| `blog.md`、`pdp.md` | 英文选购指南和详情页 |
| `meta_and_schema.json` | 两页的 Meta、BlogPosting 和 Product JSON-LD |
| `fact_trace.json` | 正文主张与商品数据路径及原值 |
| `qa_report.json` | 字数、FAQ、缺失字段、隔离状态及每次质检 |
| `de_ai_comparison.md` | 至少两组英文段落的润色对照与修改依据 |

## 四场景评估

评估覆盖 LUMA 标准输入、诱导主张、缺失价格和洗护，以及 ORBIT 跨品类。默认使用 Blog 1200–1500 词和 PDP 250–400 词。每个通过的场景生成独立目录，报告汇总词数、FAQ、已核实主张、润色对照和模型用量。[归档评估报告](deliverables/eval_summary.md)

```shell
python tests/run_eval.py --mock --output deliverables/local-eval-mock
python -m src.cli eval --mock --use-json-word-count --output deliverables/local-eval-short
```

阿里百炼通过同一个 OpenAI SDK 客户端连接。已有 `DASHSCOPE_API_KEY` 环境变量时，PowerShell 可直接运行以下命令。业务空间专用端点可通过 `DASHSCOPE_BASE_URL` 指定。[百炼 OpenAI Chat 兼容接口](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)

```powershell
$env:OPENAI_PROVIDER = 'dashscope'
$env:MODEL_NAME = 'qwen-plus'
python tests/run_eval.py --output deliverables/local-eval-dashscope
```

`eval` 与 `tests/run_eval.py` 使用同一实现。可用 `--workers 2` 或 `--workers 4` 并发评估，未全部通过时命令返回非零状态。重跑时指定新的输出目录即可保留已归档结果。

## 多模态配图

同一命令按商品 JSON 和可配置镜头清单生成两个用途、两个版本的英文 Prompt、负向约束、建议参数、Caption 和 Alt Text。镜头配置按默认模板、品类前缀、SKU 的顺序覆盖。LUMA 横幅使用白色衬衫和通勤场景，PDP 主图使用浅蓝色长袖宽松版型。[镜头清单](data/shot_briefs.json) · [两张成图、对比和生成记录](deliverables/images/metadata.md)

**Mode B · 手动出图。** 首次执行会导出 `prompts.json` 和 `metadata.md`，供你把 Prompt 交给任意图像工具。将四张原图分别命名为 `blog_banner_v1.png`、`blog_banner_v2.png`、`pdp_image_v1.png`、`pdp_image_v2.png` 并放入输出目录的 `raw/`，再执行同一命令。也可使用 JPG、JPEG 或 WebP 原图，保留相同的文件名主体。用 `--generation-log` 可补充实际 Prompt、编辑参考和实测 Seed。

```shell
python -m src.cli images data/AIGC_LUMA_product.json --output deliverables/local-luma-images
python -m src.cli images data/AIGC_ORBIT_product.json --output deliverables/local-orbit-images
```

**Mode A · API 出图。** 设置 `IMAGE_API_KEY`，使用 `IMAGE_BASE_URL` 与 `IMAGE_MODEL` 选择支持 OpenAI Images API 的端点。默认模型为 `gpt-image-1`。管线记录请求的尺寸和 Prompt，并保留原始响应图。

```shell
python -m src.cli images data/AIGC_LUMA_product.json --mode api --output deliverables/local-luma-api
```

Pillow 统一画幅、添加右下角的 `AI Visual Illustration | AI视觉示意` 标签，并拼接两个镜头的 V1/V2。仓库随附水印和对比标题所需的字形子集，以便 Windows、macOS 和 Linux 复现双语排版。工作台的「视觉资产」视图可直接查看已归档版本。[字体来源](https://github.com/notofonts/noto-cjk/tree/523d033d6cb47f4a80c58a35753646f5c3608a78/Sans) · [SIL OFL](src/assets/fonts/OFL.txt)

## Scaling to 100 SKUs: Multimodal Production Architecture

以下方案用于批量生产。每个 SKU 对应 Blog 和 PDP 两个镜头，100 个 SKU 的首轮队列包含 200 个图像任务。当前 Demo 支持模板、双模式生图和后处理，可用下列流程扩展自动质检与人工审核。

```mermaid
flowchart TD
    A["校验 SKU JSON 和参考图"] --> B["分层模板编译与任务入队"]
    B --> C{"可用的实物参考图"}
    C -->|有| D["锁定商品主体，生成新场景"]
    C -->|无| E["注入品牌风格与固定 Seed"]
    D --> F["生成图与元数据"]
    E --> F
    F --> G["尺寸、标注与 VLM 质检"]
    G -->|可修复且剩余预算| H["按失败字段修正 Prompt"]
    H --> F
    G -->|高置信且全部规则通过| I["归档并发布"]
    G -->|中置信或证据不完整| J["进入人工审核队列"]
    G -->|低置信、严重错配或耗尽预算| K["告警并转人工"]
    J -->|批准| I
    K -->|批准| I
```

1. **JSON 驱动的分层模板。** 先校验商品字段，再按品类和 SKU 解析镜头。服装注入颜色、材质和版型，饮具注入容量与杯盖，配饰使用材质和连接件等已确认字段。将 SKU、镜头、输入哈希和模板版本写入幂等键。工作队列按供应商配额限制并发，版本、模型和请求参数随结果入库。
2. **视觉一致性。** 有实物白底图时，以 IP-Adapter、FLUX Redux 或 ControlNet 约束商品主体和轮廓，将背景变化限制在商品之外。缺少实物参考时使用品牌视觉参考，并为每个 SKU 镜头计算稳定的 Seed。保存参考图哈希与裁切参数，明确标注 AI 示意图。
3. **VLM 闭环质检。** 先检查尺寸和水印，再让视觉模型按已确认字段逐项检查颜色、袖长或杯盖、材质观感和畸变，返回字段、证据、判定和置信度。对可修正的问题只加强相应 Prompt 或参考约束，每个镜头最多重试 3 次。所有版本保留前后差异和失败原因。
4. **HITL 分级流转。** 用人工标注样本校准置信度。试运行可将置信度 ≥0.90 且所有必检项通过的作品自动入库，0.65–0.89 或证据不足的进入常规审核。低于 0.65、核心商品属性错配或重试耗尽的任务告警转人工。发布端只消费已批准的资产版本。

## 5 分钟 Demo 提纲

| 时间 | 操作 |
| --- | --- |
| 0:00–0:40 | 启动工作台，介绍两个官方 SKU 和离线 Mock。 |
| 0:40–1:40 | 跑 LUMA 标准场景，查看六节点 SSE、字数和交付文件。 |
| 1:40–2:30 | 切换诱导和缺失字段场景，对照隔离结果以及 Product JSON-LD 的 `offers`。 |
| 2:30–3:25 | 切换 ORBIT，核对选购维度、容量溯源和润色对照。 |
| 3:25–4:30 | 查看白色横幅、浅蓝色 PDP 和 V1/V2 对比，展示水印与生成记录。 |
| 4:30–5:00 | 用 100 SKU 架构图讲解批量任务、质检重试及人工流转。 |

## 开发检查

```shell
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

每次推送和 Pull Request 运行 Python 3.10 与 3.12 的检查矩阵。分支、提交信息和最终交付约定见 [GitHub 提交规范](GITHUB_STANDARDS.md)。

## 交付自检

- [x] 工程、CLI、Web 工作台、依赖清单和配置占位符齐全。
- [x] 四场景报告及 LUMA、ORBIT 的英文内容、JSON-LD、事实溯源和润色记录已归档。[评估报告](deliverables/eval_summary.md)
- [x] 两张 AI 示意成图、V1/V2 对比、生成 Prompt、参数、Caption 和 Alt Text 已归档。[视觉交付](deliverables/images/metadata.md)
- [x] 本地密钥、原图目录和 Python 缓存已加入忽略规则。
- [x] 100 SKU 架构和约 5 分钟演示提纲已整理。
- [ ] 提交者本人配音的演示录屏。
