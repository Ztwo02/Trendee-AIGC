# Trendee AIGC

[English README](README.md)

Trendee AIGC 根据商品目录生成英文选购指南和商品详情页（PDP），并输出搜索元数据、Schema.org JSON-LD、事实溯源和质检报告，便于对照商品目录核查文案。配图工具可生成镜头简报和带水印的商品示意图。命令行和网页工作台均提供 LUMA 衬衫与 ORBIT 水瓶的离线示例。

[选购指南示例](deliverables/luma_output/normal/blog.md) · [商品详情页示例](deliverables/luma_output/normal/pdp.md)

## 快速开始

需要 Git 和 Python 3.10 或更高版本。克隆仓库并创建虚拟环境。

```bash
git clone https://github.com/Ztwo02/Trendee-AIGC.git
cd Trendee-AIGC
python -m venv .venv
```

| 终端 | 激活虚拟环境 |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS 或 Linux | `source .venv/bin/activate` |

安装依赖并用离线 Mock 模式生成示例。命令结束后会打印输出路径，该模式无需 API 密钥。

```bash
python -m pip install -r requirements.txt
python -m src.cli generate data/AIGC_LUMA_product.json --mock
```

使用网页工作台时，先启动本地服务，再打开页面、选择场景并运行。[本地工作台](http://127.0.0.1:8000/)

```bash
python -m src.cli serve
```

## 模型配置

在线文本生成通过 OpenAI Python SDK 调用兼容 Chat Completions 的服务。在终端设置下列环境变量，或将 `.env.example` 复制为 `.env` 后填写对应服务的配置。终端环境变量优先。[环境变量模板](.env.example)

| 设置 | OpenAI 或兼容服务 | 阿里云百炼 |
| --- | --- | --- |
| 服务 | `OPENAI_PROVIDER=openai` | `OPENAI_PROVIDER=dashscope` |
| API 密钥 | `OPENAI_API_KEY` | `DASHSCOPE_API_KEY` |
| 模型 | `MODEL_NAME` | `MODEL_NAME`，例如 `qwen-plus` |
| 自定义端点 | `OPENAI_BASE_URL` | `DASHSCOPE_BASE_URL` |

服务端不支持 JSON 模式时，设置 `OPENAI_JSON_MODE=false`。`OPENAI_TIMEOUT_SECONDS` 默认为 90 秒。

环境中已有 `DASHSCOPE_API_KEY` 时，可在 PowerShell 中执行以下命令，通过百炼模型运行评估。从同一终端启动网页工作台也可使用在线模型。[百炼兼容接口文档](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)

```powershell
$env:OPENAI_PROVIDER = 'dashscope'
$env:MODEL_NAME = 'qwen-plus'
python -m src.cli eval --output deliverables/local-eval-dashscope
```

## 使用方法

### 生成商品内容

以示例为模板准备 UTF-8 JSON 文件，填写品牌、商品编号和类目、`product.facts` 中的已确认属性、目标受众、内容需求和站内相对路径。选购指南会以商品路径作为站内链接。已确认价格需提供有限且非负的 `product.facts.price.value`，以及三位大写货币代码 `product.facts.price.currency`。[LUMA 示例数据](data/AIGC_LUMA_product.json) · [ORBIT 示例数据](data/AIGC_ORBIT_product.json) · [输入模型](src/schemas.py)

```bash
python -m src.cli generate data/AIGC_ORBIT_product.json --mock --output deliverables/local-orbit
```

`--output` 需要指向新目录。省略该选项时，`generate` 会创建 `deliverables/local-<run-id>/`。选购指南默认 1,200–1,500 词，商品详情页默认 250–400 词。添加 `--use-json-word-count` 可使用输入文件中的选购指南字数范围，两份示例均为 600–800 词。

### 运行评估

评估覆盖 LUMA 完整数据、无依据卖点请求、LUMA 字段缺失和 ORBIT 跨品类生成。添加 `--mock` 可离线运行，省略它则使用已配置的服务。使用 `--workers` 指定 1 至 4 个并发任务。`generate` 和 `eval` 在校验失败时返回退出码 2。

```bash
python -m src.cli eval --mock --output deliverables/local-eval-mock
```

归档中的四个用例均通过了阿里云百炼 `qwen-plus` 评估。报告包含生成页面、结构化数据、事实溯源和质检记录的链接。[评估报告](deliverables/eval_summary.md)

### 生成商品配图

首次运行手动模式会导出镜头简报和提示词。完成出图后，把四张原图放入输出目录的 `raw/` 文件夹，文件名分别为 `blog_banner_v1`、`blog_banner_v2`、`pdp_image_v1` 和 `pdp_image_v2`，支持 PNG、JPG、JPEG 和 WebP。再次运行命令即可添加水印并生成对比图。[镜头简报](data/shot_briefs.json)

```bash
python -m src.cli images data/AIGC_LUMA_product.json --output deliverables/local-luma-images
```

可用 `--raw-dir` 指定原图目录，用 `--generation-log` 记录出图工具和各图的参数。使用 API 出图时，设置 `IMAGE_API_KEY`，并可选配 `IMAGE_BASE_URL` 或 `IMAGE_MODEL`。默认图像模型为 `gpt-image-1`。

```bash
python -m src.cli images data/AIGC_LUMA_product.json --mode api --output deliverables/local-luma-api
```

| 归档图片 | 说明 |
| --- | --- |
| [选购指南横幅](deliverables/images/blog_banner.png) | 火车站大厅里的白色 LUMA 衬衫，1536 × 864 |
| [商品详情主图](deliverables/images/pdp_image.png) | 棚拍浅蓝色 LUMA 长袖衬衫，1024 × 1024 |
| [V1/V2 对比图](deliverables/images/comparison_v1_vs_v2.png) | 横幅和商品详情主图的并排版本对比 |

出图记录包含图片说明、替代文本、提示词与参数。[图片元数据](deliverables/images/metadata.md) · [提示词记录](deliverables/images/prompts.json)

## Web API

本地工作台实时显示运行进度，并提供生成文件、质检结果和配图画廊。服务运行时可查看 API 文档。[本地 OpenAPI 文档](http://127.0.0.1:8000/docs)

| 端点 | 响应 |
| --- | --- |
| `GET /api/config` | 可用场景、工作流节点和在线服务可用性 |
| `POST /api/runs` | 所选场景的服务器发送事件流 |
| `GET /api/gallery` | 归档图片地址、图片说明和替代文本 |
| `GET /api/gallery/{name}` | 指定的归档 PNG |

运行事件流先发出 `run`，再发送 `node` 进度事件，最后返回 `result` 或 `run_error`。读取产物前可检查 `result.qa.passed`。

```powershell
'{"scenario":"orbit-normal","mock":true,"use_json_word_count":true}' |
  curl.exe -N -H 'Content-Type: application/json' --data-binary '@-' http://127.0.0.1:8000/api/runs
```

## 输出文件

内容生成通过质检后，命令行会写出下列文件。质检覆盖字数、常见问题数量、站内链接、卖点和 JSON-LD。事实溯源记录每项引用卖点对应的目录路径和原始值。商品目录提供有效价格时，Product JSON-LD 包含 `offers`。

| 文件 | 内容 |
| --- | --- |
| `blog.md` | 英文选购指南 |
| `pdp.md` | 英文商品详情页 |
| `meta_and_schema.json` | 页面标题和描述、BlogPosting 与 Product JSON-LD |
| `fact_trace.json` | 已核实的卖点及商品目录出处 |
| `qa_report.json` | 校验记录、计数、缺失字段和额外请求隔离结果 |
| `de_ai_comparison.md` | 文案修改前后的对照和说明 |

## Scaling to 100 SKUs: Multimodal Production Architecture（100 SKU 多模态规模化架构）

将当前双镜头配图管线扩展至 100 个 SKU 时，首轮共产生 200 个图像任务（每个 SKU 对应 1 张 Blog 横幅与 1 张 PDP 主图）。生产架构在现有 [src/image_pipeline.py](src/image_pipeline.py) 与 [data/shot_briefs.json](data/shot_briefs.json) 基础上，引入 VLM 自动闭环质检与人工分级审核（HITL）。[双语完整架构文档](docs/multimodal-scaling.md)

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

1. **JSON 驱动的分层 Prompt 模板引擎**：先校验目录事实，再按 `defaults -> category -> SKU` 三层解析镜头配置。服装自动注入颜色、材质、版型，饮具注入容量与杯盖，配饰注入确认的扣件或背带；以 `(sku, placement, input_hash, template_version)` 作为幂等去重键，并按供应商配额控流与归档全量参数。
2. **视觉一致性保障**：有实物白底图时采用 IP-Adapter / FLUX Redux / ControlNet 锁定主体轮廓与材质，仅替换场景背景；无实物参考图时通过 Brand Style Reference + 固定 Seed 策略控制画风与色温，并随版本保存参考图哈希、裁切参数和 `AI Visual Illustration | AI视觉示意` 合规标注。
3. **VLM 闭环质检与错误重试**：先执行尺寸与水印确定性校验，再调用视觉语言模型核对颜色、袖长/杯盖、面料观感与结构畸变，输出结构化的 `(字段, 证据, 判定, 置信度)`；对可修复缺陷仅针对失败字段调整 Prompt 权重或参考条件，单镜头最多重试 3 次，保留全部迭代记录。
4. **人工审核（HITL）分级流转**：基于标注样本校准置信度阈值：高置信（`>= 0.90` 且必检项全通过）自动入库发布，中置信（`0.65–0.89`）或视觉证据不全进入常规人工审核队列，低置信（`< 0.65`）、核心属性错配或重试耗尽则告警转人工处理。发布端仅消费已批准版本。

## 5 分钟 Demo 演示提纲

| 时间 | 演示重点 |
| --- | --- |
| 0:00–0:35 | 仓库结构、CI 与单测（`pytest -q`）及全历史密钥扫描（`scripts/check_secrets.py`）。 |
| 0:35–1:40 | 启动 FastAPI/SSE 工作台（`python -m src.cli serve`），运行 `LUMA · 标准输入`，查看 6 节点实时进度、GEO 预览与内链、事实溯源、去 AI 味对照及 `/docs`。 |
| 1:40–2:35 | 切换 `诱导主张` 隔离与 `缺失字段` 下 Product JSON-LD 自动省略 `offers`，展示 `deliverables/eval_summary.md` 中真实 `qwen-plus` 3 轮质检回环记录。 |
| 2:35–3:20 | 零代码改动切换至 `ORBIT · 跨品类`，验证水杯选购维度（`600 mL`、`screw-top lid`）与 `--use-json-word-count` 切换。 |
| 3:20–4:30 | 展示带水印的 LUMA 横幅（16:9）、PDP 主图（1:1）、`comparison_v1_vs_v2.png`、`shot_briefs.json` 与 `metadata.md`。 |
| 4:30–5:00 | 结合 100 SKU Mermaid 架构图讲解分层模板、一致性约束、VLM 重试与 HITL 分流后收尾。 |

## 开发与支持

在仓库根目录执行以下检查。GitHub Actions 在 Python 3.10 和 3.12 上运行检查。[CI 工作流](.github/workflows/ci.yml) · [GitHub 提交规范](GITHUB_STANDARDS.md)

```bash
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

## 最终交付自检清单

- [x] 核心工作流（`src/`）、CLI、FastAPI/SSE 网页工作台、`requirements.txt`、`.env.example` 与 CI 检查全部就绪。
- [x] `.gitignore` 已屏蔽 `.env`、`__pycache__/`、`.venv/` 与未处理原图目录 `deliverables/images/raw/`，密钥扫描零风险。
- [x] 第一题真实模型（`qwen-plus`）4/4 通过产物已归档（`luma_output/{normal,unsupported_claim,missing_data}`、`orbit_output` 与 [eval_summary.md](deliverables/eval_summary.md)）。
- [x] 第二题带水印最终成图（[blog_banner.png](deliverables/images/blog_banner.png)、[pdp_image.png](deliverables/images/pdp_image.png)）、[comparison_v1_vs_v2.png](deliverables/images/comparison_v1_vs_v2.png) 与 [metadata.md](deliverables/images/metadata.md) 已归档。
- [x] 100 SKU 多模态规模化架构（Mermaid 流程图 + 4 模块设计）与 5 分钟演示提纲已写入 `README.md` / `README.zh-CN.md`。
- [ ] 提交者本人配音的约 5 分钟实操录屏。

可通过 GitHub Issues 提问或报告问题。提交变更时使用 Conventional Commits 格式。[问题反馈](https://github.com/Ztwo02/Trendee-AIGC/issues) · [贡献者](https://github.com/Ztwo02/Trendee-AIGC/graphs/contributors)
