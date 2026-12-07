# Trendee AIGC

从产品 JSON 生成英文 GEO 选购指南、产品详情页（PDP）、Meta、Schema.org JSON-LD 和事实溯源。仓库包含 LUMA 和 ORBIT 两个虚构商品的官方样例，并提供离线 Mock、命令行和 FastAPI 工作台。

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

商品属性以动态 JSON 路径传给模型。生成后会检查字数、FAQ、内链、黑名单和 JSON-LD，审核器为正文产品主张提供可回查的原文、路径和原始值。产品仅在价格数值和货币齐全时包含 `offers`。润色后复检数字、定位比对段落并重新核查引用路径。生成最多重写两次，通过后导出以下六个文件。

| 文件 | 内容 |
| --- | --- |
| `blog.md`、`pdp.md` | 英文选购指南和详情页 |
| `meta_and_schema.json` | 两页的 Meta、BlogPosting 和 Product JSON-LD |
| `fact_trace.json` | 正文主张与商品数据路径及原值 |
| `qa_report.json` | 字数、FAQ、缺失字段、隔离状态及每次质检 |
| `de_ai_comparison.md` | 至少两组英文段落的润色对照与修改依据 |

Mock 使用可重复的本地内容和证据来验证工作流。实时模型评估安排在实施计划的 Phase 3。视觉资产视图读取 `deliverables/images/` 中已归档的 `blog_banner.png`、`pdp_image.png` 和 `comparison_v1_vs_v2.png`，配图生产安排在 Phase 4。

## 开发检查

```shell
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

每次推送和 Pull Request 运行 Python 3.10 与 3.12 的检查矩阵。分支、提交信息和最终交付约定见 [GitHub 提交规范](GITHUB_STANDARDS.md)。
