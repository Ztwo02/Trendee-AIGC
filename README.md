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

## 开发检查

```shell
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

每次推送和 Pull Request 运行 Python 3.10 与 3.12 的检查矩阵。分支、提交信息和最终交付约定见 [GitHub 提交规范](GITHUB_STANDARDS.md)。
