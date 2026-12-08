# Trendee AIGC

[Chinese README](README.zh-CN.md)

Trendee AIGC turns a product catalog into an English buying guide, a product detail page (PDP), search metadata, Schema.org JSON-LD, a fact trace, and product illustrations. The demo includes two fictional catalog fixtures, LUMA and ORBIT, and provides a Python CLI and a browser console for reviewing results. GEO stands for Generative Engine Optimization.

[Live evaluation report](deliverables/eval_summary.md) · [Image generation records](deliverables/images/metadata.md) · [v1.0.0](https://github.com/Ztwo02/Trendee-AIGC/tree/v1.0.0)

## Quick start

Use Python 3.10 or newer. Run the following commands from a terminal.

```bash
git clone https://github.com/Ztwo02/Trendee-AIGC.git
cd Trendee-AIGC
python -m venv .venv
```

Activate the virtual environment with the command for your shell.

| Shell | Command |
| --- | --- |
| Windows PowerShell | `.\.venv\Scripts\Activate.ps1` |
| macOS or Linux | `source .venv/bin/activate` |

In PowerShell, you can also run the commands with `.\.venv\Scripts\python.exe` in place of `python`.

Install the dependencies and generate a sample bundle with the offline Mock provider. The command prints the output directory.

```bash
python -m pip install -r requirements.txt
python -m src.cli generate data/AIGC_LUMA_product.json --mock
```

Start the FastAPI console from the same virtual environment.

```bash
python -m src.cli serve
```

Open the console, choose a scenario, and press the run button below the scenario controls. The console defaults to offline Mock. [Open the local console](http://127.0.0.1:8000/)

## Product inputs

Use either fixture as a template for a new SKU. The CLI accepts a UTF-8 JSON file and validates it before generation. [LUMA linen shirt](data/AIGC_LUMA_product.json) · [ORBIT reusable bottle](data/AIGC_ORBIT_product.json)

| Field | What to supply |
| --- | --- |
| `brand` | Brand name and description |
| `product` | SKU (`id`), product name, category path, confirmed `facts`, and suggested use scenarios |
| `target_audience` | Intended shoppers |
| `content_requests` | Output language (`en` for this demo), a Blog topic and word range, and the PDP request |
| `suggested_paths` | Site-relative Blog and product paths. The Blog uses the product path as its internal link. |
| `unsupported_claims` and `test_scenarios` | Optional prohibited claims and named regression inputs |

Use `product.facts` for verified attributes such as material, color variants, or capacity. The workflow traces nested values and array elements back to their exact paths. A confirmed price requires a finite non-negative number in `product.facts.price.value` and a three-letter uppercase currency in `product.facts.price.currency`. [Input schema](src/schemas.py)

## CLI and live model configuration

| Command | Use it to |
| --- | --- |
| `python -m src.cli generate <product-json>` | Generate one Blog and PDP. Add `--mock` for offline mode, `--scenario unsupported_claim` or `--scenario missing_data` for the bundled LUMA cases, or `--user-extra-request` to test isolation with your own input. |
| `python -m src.cli eval` | Run all four evaluation cases. `tests/run_eval.py` is an equivalent entry point. |
| `python -m src.cli images <product-json>` | Export image briefs or generate and process the images. |
| `python -m src.cli serve` | Start the console. `--host` and `--port` default to `127.0.0.1` and `8000`. |

The default target is 1200–1500 words for the Blog and 250–400 for the PDP. For `generate` and `eval`, `--use-json-word-count` uses the Blog range from the input JSON. Both fixtures specify 600–800 words. `generate` writes to `deliverables/local-<id>/` by default. Use a fresh `--output` directory to keep previous runs. For `generate` and `eval`, exit code `2` indicates that one or more cases failed QA or evaluation.

Live text generation uses the standard OpenAI SDK and an OpenAI-compatible Chat Completions endpoint. Configure process environment variables or copy `.env.example` to a local `.env` file. Process variables take precedence. [Environment template](.env.example)

| Setting | OpenAI-compatible service | Alibaba Cloud Model Studio |
| --- | --- | --- |
| `OPENAI_PROVIDER` | `openai` | `dashscope` |
| API key | `OPENAI_API_KEY` | `DASHSCOPE_API_KEY` |
| Model | `MODEL_NAME` | `MODEL_NAME=qwen-plus` for the archived evaluation |
| Endpoint | `OPENAI_BASE_URL` when using a custom endpoint | `DASHSCOPE_BASE_URL` when the key requires a region- or workspace-specific endpoint |
| Structured output and timeout | `OPENAI_JSON_MODE` defaults to `true`. Set it to `false` for endpoints without JSON mode. `OPENAI_TIMEOUT_SECONDS` defaults to 90. | Same settings |

With `DASHSCOPE_API_KEY` already available in the environment, select Model Studio in PowerShell and run the live evaluation. The same settings enable live generation in the browser console when you start `serve` from that shell. [Model Studio compatibility guide](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)

```powershell
$env:OPENAI_PROVIDER = 'dashscope'
$env:MODEL_NAME = 'qwen-plus'
python tests/run_eval.py --output deliverables/local-eval-dashscope
```

## Web console and API

The console shows the six workflow stages, elapsed time, and model token usage. After a run, review the GEO pages, structured data, fact citations, before-and-after copy edits, and QA report. Download approved files from the review panes. The gallery reads the archived images from `deliverables/images/`.

| Endpoint | Behavior |
| --- | --- |
| `GET /api/config` | Lists scenarios, workflow nodes, and live-provider availability. |
| `POST /api/runs` | Starts a preset scenario and returns a `text/event-stream` response. |
| `GET /api/gallery` | Lists archived image URLs, captions, and alt text. |
| `GET /api/gallery/{name}` | Serves one of the archived PNGs. |

Run this PowerShell example while the local server is up. The scenario ID matches the one used in the results table below. [Local Swagger documentation](http://127.0.0.1:8000/docs)

```powershell
'{"scenario":"orbit-normal","mock":true,"use_json_word_count":true}' |
  curl.exe -N -H 'Content-Type: application/json' --data-binary '@-' http://127.0.0.1:8000/api/runs
```

The stream starts with `run`, reports progress with `node`, and ends with `result` or `run_error`. Check `result.qa.passed` before consuming `result.artifacts`. A live run with no provider configured returns HTTP 409.

## Workflow and QA

```mermaid
flowchart LR
    A["Parse catalog and isolate extra requests"] --> B["Plan the buying guide"] --> C["Generate content"] --> D["Audit facts and validate"]
    D -->|Pass| E["Copy-edit and revalidate"] -->|Pass| F["Export artifacts"]
    D -->|QA feedback| C
    E -->|QA feedback| C
```

The workflow isolates optional user requests from the catalog, then plans four or five buying dimensions. The live model writes the Blog and PDP introduction. The PDP's confirmed specifications are rendered directly from the input. QA checks word counts, at least three FAQs per page, the Blog's internal link, prohibited claims, and JSON-LD. The fact trace ties actual quotations to the corresponding catalog values. Product JSON-LD includes `offers` only when the price is valid.

The copy-edit step retains before-and-after paragraphs and reruns validation. Each run allows up to two rewrites. Once QA passes, the CLI exports the following files. [Workflow implementation](src/graph.py)

| File | Contents |
| --- | --- |
| `blog.md` | English GEO buying guide |
| `pdp.md` | English product detail page |
| `meta_and_schema.json` | Page titles and descriptions, plus BlogPosting and Product JSON-LD |
| `fact_trace.json` | Verified product claims, catalog paths, and exact source values |
| `qa_report.json` | List of validation attempts, word and FAQ counts, missing fields, and request isolation |
| `de_ai_comparison.md` | At least two English before-and-after copy edits with reasons |

## Evaluation results

The archived run passed all four cases using Model Studio's `qwen-plus`. The three LUMA cases came from the same run. ORBIT passed a targeted rerun with the same model. All four cases have at least five verified claims and two copy-edit comparisons. [Complete report and artifact links](deliverables/eval_summary.md)

| Web scenario | Verification | Blog / PDP words | Verified claims | QA record |
| --- | --- | ---: | ---: | --- |
| `luma-normal` | Complete catalog, including the confirmed offer | 1469 / 304 | 8 | [QA](deliverables/luma_output/normal/qa_report.json) |
| `luma-unsupported` | Request to add unsupported claims is isolated | 1453 / 287 | 10 | [QA](deliverables/luma_output/unsupported_claim/qa_report.json) |
| `luma-missing` | Price and care are skipped. Product JSON-LD omits `offers`. | 1388 / 281 | 12 | [QA](deliverables/luma_output/missing_data/qa_report.json) |
| `orbit-normal` | The buying guide changes category and traces the 600 mL capacity to the catalog | 1426 / 289 | 19 | [QA](deliverables/orbit_output/qa_report.json) |

Run the whole suite offline in a fresh output directory. Use `--workers 2` or `--workers 4` for concurrent cases. The output directory receives a summary and one bundle per passing case.

```bash
python tests/run_eval.py --mock --output deliverables/local-eval-mock
python -m src.cli eval --mock --use-json-word-count --output deliverables/local-eval-short
```

## Image pipeline

The pipeline combines default shot briefs, category overrides, and SKU overrides in that order. It exports English prompts for V1 and V2, negative prompts, suggested parameters, captions, and alt text. [Shot briefs](data/shot_briefs.json) · [Exact prompts and parameters](deliverables/images/prompts.json)

| Archived image | Contents |
| --- | --- |
| [Blog banner](deliverables/images/blog_banner.png) | White LUMA shirt in a railway concourse, 1536 × 864 (16:9) |
| [PDP hero](deliverables/images/pdp_image.png) | Light Blue, relaxed-fit LUMA long-sleeve shirt in a studio, 1024 × 1024 (1:1) |
| [V1/V2 comparison](deliverables/images/comparison_v1_vs_v2.png) | Side-by-side review of the banner and PDP revisions |

### Mode B · Manual generation

Run the command to export the shot briefs. Generate the four images with your image tool and place them in `raw/` under the output directory. Name them `blog_banner_v1.png`, `blog_banner_v2.png`, `pdp_image_v1.png`, and `pdp_image_v2.png`. JPG, JPEG, and WebP inputs also work with the same stems. Run the command again to produce the watermarked PNGs and the comparison.

```bash
python -m src.cli images data/AIGC_LUMA_product.json --output deliverables/local-luma-images
```

Use `--raw-dir` for an existing raw-image folder and `--generation-log` for a JSON generation record. The record can store the tool, model, actual prompt, reference, and applied seed per variant. For the archived example, Codex ImageGen produced the four raw images and Mode B added the bilingual watermark and assembled the comparison. The metadata records the raw-file hashes and separates suggested seeds from those reported by the generation tool. [Generation history, captions, and alt text](deliverables/images/metadata.md)

### Mode A · Image API

Set `IMAGE_API_KEY` and use `IMAGE_BASE_URL` and `IMAGE_MODEL` to select an OpenAI-compatible Images endpoint. The default model is `gpt-image-1`. The pipeline requests four variants and retains the raw images in the output's `raw/` directory. The API integration is covered by tests with simulated responses.

```bash
python -m src.cli images data/AIGC_LUMA_product.json --mode api --output deliverables/local-luma-api
```

Use the same command with the ORBIT product JSON and a fresh output directory to export drinkware prompts. Pillow uses the bundled font subset for the English and Chinese watermark and comparison labels. [Font source](https://github.com/notofonts/noto-cjk/tree/523d033d6cb47f4a80c58a35753646f5c3608a78/Sans) · [SIL Open Font License](src/assets/fonts/OFL.txt)

## Scaling to 100 SKUs: Multimodal Production Architecture

The proposed production design creates two image jobs per SKU, for 200 jobs in the first batch. It extends the existing template and image pipeline with visual-language model (VLM) QA and human review.

```mermaid
flowchart TD
    A["Validate SKU JSON and reference assets"] --> B["Compile layered shot briefs and queue jobs"]
    B --> C{"Product reference available"}
    C -->|Yes| D["Preserve the product and generate the scene"]
    C -->|No| E["Apply brand references and a stable seed"]
    D --> F["Generate image and metadata"]
    E --> F
    F --> G["Check dimensions, watermark, and VLM findings"]
    G -->|Fixable within retry budget| H["Adjust the prompt for the failed fields"]
    H --> F
    G -->|High confidence and all checks pass| I["Archive and publish"]
    G -->|Medium confidence or incomplete evidence| J["Queue for human review"]
    G -->|Low confidence, major mismatch, or retries exhausted| K["Escalate for human review"]
    J -->|Approved| I
    K -->|Approved| I
```

1. **Layered templates.** Validate catalog facts and resolve a brief per SKU and placement. Pass material and fit for apparel, capacity and lid for drinkware, and confirmed closures or attachments for accessories. Deduplicate jobs using SKU, placement, input hash, and template version. Limit worker concurrency to the provider quota and save the request parameters with each version.
2. **Visual consistency.** With a reference photo, use IP-Adapter, FLUX Redux, or ControlNet to preserve product features while varying the scene. Without a product reference, use a brand reference and a stable seed per SKU and placement. Save reference hashes, cropping parameters, and image disclosure with each version.
3. **Closed-loop VLM QA.** Check dimensions and watermark, then evaluate confirmed attributes such as color, sleeve length or lid, material appearance, and distortion. Return the field, evidence, verdict, and confidence for every check. Retry a fixable image up to three times, adjusting the prompt or reference for the failed fields. Retain every version and failure reason.
4. **Human-in-the-loop routing.** Calibrate confidence with labeled examples. A pilot can auto-publish at confidence ≥0.90 when all required checks pass. Send scores from 0.65 to below 0.90 or incomplete evidence to the review queue. Escalate lower confidence, product mismatches, or exhausted retries. The publishing layer only reads approved versions.

## Five-minute demo

| Time | Show |
| --- | --- |
| 0:00–0:40 | Start the console and introduce the LUMA and ORBIT fixtures and offline Mock mode. |
| 0:40–1:40 | Run LUMA normal. Watch the six SSE stages and inspect the Blog, PDP, and QA. |
| 1:40–2:30 | Run the unsupported and missing-data cases. Check request isolation and the result for Product JSON-LD `offers`. |
| 2:30–3:25 | Switch to ORBIT and show the buying dimensions, capacity trace, and copy-edit comparison. |
| 3:25–4:30 | Open the gallery and compare the two final images and their V1/V2 revisions. |
| 4:30–5:00 | Explain batch scheduling, visual QA, retries, and human review using the 100-SKU diagram. |

## Repository layout

```text
data/                   Product fixtures and image shot briefs
src/cli.py              Generate, evaluate, render images, and serve
src/graph.py            LangGraph content workflow
src/llm_client.py       OpenAI-compatible model adapter
src/image_pipeline.py   Image briefs, generation, watermark, and comparison
src/web_app.py          FastAPI and SSE
src/static/            Browser console
tests/                  Unit, integration, and evaluation entry points
deliverables/           Live evaluation bundles and archived visual assets
scripts/check_secrets.py  Credential scan for staged files and Git history
```

## Development checks

```bash
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

GitHub Actions runs the checks on Python 3.10 and 3.12. Follow the repository's branch and Conventional Commit rules when submitting changes. [CI workflow](.github/workflows/ci.yml) · [GitHub submission standards](GITHUB_STANDARDS.md)

## Delivery checklist

- [x] CLI, browser console, dependencies, and environment template.
- [x] Four live evaluation cases with LUMA and ORBIT content, JSON-LD, fact traces, and copy-edit comparisons.
- [x] Two watermarked final images, V1/V2 comparison, prompts, parameters, captions, and alt text.
- [x] Local credential files, raw image inputs, and Python caches covered by Git ignore rules.
- [x] A 100-SKU architecture and a five-minute demo outline.
- [ ] Screen recording with the submitter's own narration.
