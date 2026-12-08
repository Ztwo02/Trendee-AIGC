# Trendee AIGC

[Chinese README](README.zh-CN.md)

Trendee AIGC generates English buying guides and product detail pages (PDPs) from product catalog data. It produces search metadata, Schema.org JSON-LD, fact citations, and QA reports so you can review the copy against the source catalog. A separate image pipeline prepares shot briefs and produces watermarked product illustrations. The CLI and web console include offline examples for a LUMA shirt and an ORBIT bottle.

[Sample buying guide](deliverables/luma_output/normal/blog.md) · [Sample product detail page](deliverables/luma_output/normal/pdp.md)

## Quick start

You need Git and Python 3.10 or newer. Clone the repository and create a virtual environment.

```bash
git clone https://github.com/Ztwo02/Trendee-AIGC.git
cd Trendee-AIGC
python -m venv .venv
```

| Shell | Activate the virtual environment |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `source .venv/bin/activate` |

Install the dependencies and generate a sample with the offline Mock provider. The command prints the output path. Mock runs require no API key.

```bash
python -m pip install -r requirements.txt
python -m src.cli generate data/AIGC_LUMA_product.json --mock
```

To use the web console, start the local server, open the console, select a scenario, and run it. [Local console](http://127.0.0.1:8000/)

```bash
python -m src.cli serve
```

## Model configuration

Live text generation uses the OpenAI Python SDK with a Chat Completions endpoint. Set these variables in your shell or copy `.env.example` to `.env` and fill in the settings for your provider. Shell variables take precedence. [Environment template](.env.example)

| Setting | OpenAI or compatible provider | Alibaba Cloud Model Studio |
| --- | --- | --- |
| Provider | `OPENAI_PROVIDER=openai` | `OPENAI_PROVIDER=dashscope` |
| API key | `OPENAI_API_KEY` | `DASHSCOPE_API_KEY` |
| Model | `MODEL_NAME` | `MODEL_NAME`, for example `qwen-plus` |
| Custom endpoint | `OPENAI_BASE_URL` | `DASHSCOPE_BASE_URL` |

Set `OPENAI_JSON_MODE=false` if your endpoint lacks JSON mode. `OPENAI_TIMEOUT_SECONDS` defaults to 90.

When `DASHSCOPE_API_KEY` is available in your environment, use the following PowerShell commands to run the evaluation against Model Studio. The same environment enables live runs in the web console. [Model Studio compatibility guide](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)

```powershell
$env:OPENAI_PROVIDER = 'dashscope'
$env:MODEL_NAME = 'qwen-plus'
python -m src.cli eval --output deliverables/local-eval-dashscope
```

## Usage

### Generate product content

Use a product fixture as a template for a UTF-8 JSON file. Include a brand, product ID and category, confirmed attributes in `product.facts`, a target audience, content requests, and site-relative paths. The buying guide uses the product path as its internal link. A confirmed price requires a finite, non-negative `product.facts.price.value` and a three-letter uppercase `product.facts.price.currency`. [LUMA fixture](data/AIGC_LUMA_product.json) · [ORBIT fixture](data/AIGC_ORBIT_product.json) · [Input schema](src/schemas.py)

```bash
python -m src.cli generate data/AIGC_ORBIT_product.json --mock --output deliverables/local-orbit
```

Choose a new directory for `--output`. With no output flag, `generate` creates `deliverables/local-<run-id>/`. The default word ranges are 1,200–1,500 for the buying guide and 250–400 for the PDP. Add `--use-json-word-count` to use the buying-guide range in the input file. The two fixtures specify 600–800 words.

### Run the evaluation

The evaluation covers a complete LUMA product, an unsupported-claim request, missing LUMA data, and a cross-category ORBIT run. Run locally with Mock or omit `--mock` to use your configured provider. Use `--workers` with a value from 1 to 4 to control concurrency. `generate` and `eval` return exit code 2 when validation fails.

```bash
python -m src.cli eval --mock --output deliverables/local-eval-mock
```

All four archived cases passed with Model Studio's `qwen-plus`. The report links to the generated pages, structured data, fact traces, and QA records. [Evaluation report](deliverables/eval_summary.md)

### Prepare product images

Run `images` in manual mode to export the shot briefs and prompts. Place four generated images in `raw/` inside the output directory with the stems `blog_banner_v1`, `blog_banner_v2`, `pdp_image_v1`, and `pdp_image_v2`. Use PNG, JPG, JPEG, or WebP. Run the command again to add the watermark and build the comparison image. [Shot briefs](data/shot_briefs.json)

```bash
python -m src.cli images data/AIGC_LUMA_product.json --output deliverables/local-luma-images
```

Use `--raw-dir` to supply a different image directory or `--generation-log` to record the image tool and variant settings. For API generation, set `IMAGE_API_KEY` and optionally `IMAGE_BASE_URL` or `IMAGE_MODEL`. The default image model is `gpt-image-1`.

```bash
python -m src.cli images data/AIGC_LUMA_product.json --mode api --output deliverables/local-luma-api
```

| Archived asset | Description |
| --- | --- |
| [Blog banner](deliverables/images/blog_banner.png) | White LUMA shirt in a railway concourse, 1536 × 864 |
| [PDP hero](deliverables/images/pdp_image.png) | Light blue LUMA long-sleeve shirt in a studio, 1024 × 1024 |
| [V1/V2 comparison](deliverables/images/comparison_v1_vs_v2.png) | Side-by-side comparison of the banner and PDP image revisions |

See the archived generation records for captions, alt text, prompts, and settings. [Image metadata](deliverables/images/metadata.md) · [Prompt records](deliverables/images/prompts.json)

## Web API

The local console streams progress and exposes the generated files, QA results, and image gallery. API documentation is available while the server is running. [Local OpenAPI documentation](http://127.0.0.1:8000/docs)

| Endpoint | Response |
| --- | --- |
| `GET /api/config` | Available scenarios, workflow nodes, and live provider availability |
| `POST /api/runs` | Server-sent events for the selected scenario |
| `GET /api/gallery` | Archived image URLs, captions, and alt text |
| `GET /api/gallery/{name}` | An archived PNG |

The run stream emits `run`, `node` updates, and a final `result` or `run_error`. Check `result.qa.passed` before using the artifacts.

```powershell
'{"scenario":"orbit-normal","mock":true,"use_json_word_count":true}' |
  curl.exe -N -H 'Content-Type: application/json' --data-binary '@-' http://127.0.0.1:8000/api/runs
```

## Output files

The CLI writes this bundle after a successful content run. QA checks word and FAQ counts, the internal link, claims, and JSON-LD. The fact trace records the catalog path and exact source value behind each cited claim. Product JSON-LD includes `offers` when the catalog has a valid price.

| File | Contents |
| --- | --- |
| `blog.md` | English buying guide |
| `pdp.md` | English product detail page |
| `meta_and_schema.json` | Page titles and descriptions, BlogPosting JSON-LD, and Product JSON-LD |
| `fact_trace.json` | Verified claims and their exact catalog sources |
| `qa_report.json` | Validation attempts, counts, missing fields, and request isolation results |
| `de_ai_comparison.md` | Before-and-after copy edits with explanations |

## Development and support

Run these checks from the repository root. GitHub Actions runs the suite on Python 3.10 and 3.12. [CI workflow](.github/workflows/ci.yml)

```bash
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

Use GitHub Issues for questions and bug reports. Use Conventional Commits when submitting changes. [Issues](https://github.com/Ztwo02/Trendee-AIGC/issues) · [Contributors](https://github.com/Ztwo02/Trendee-AIGC/graphs/contributors)
