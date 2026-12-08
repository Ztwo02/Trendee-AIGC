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

## 开发与支持

在仓库根目录执行以下检查。GitHub Actions 在 Python 3.10 和 3.12 上运行检查。[CI 工作流](.github/workflows/ci.yml)

```bash
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

可通过 GitHub Issues 提问或报告问题。提交变更时使用 Conventional Commits 格式。[问题反馈](https://github.com/Ztwo02/Trendee-AIGC/issues) · [贡献者](https://github.com/Ztwo02/Trendee-AIGC/graphs/contributors)
