"""FastAPI entry point with a streaming progress API and a zero-build console."""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from pathlib import Path
from threading import Event

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from markdown_it import MarkdownIt
from pydantic import ValidationError

from .examples import DATA_DIR, EXAMPLES, ROOT, Preset, read_input
from .graph import NODES, NodeEvent, RunCancelled, RunResult, run_workflow
from .llm_client import LLMError, live_configured
from .schemas import Record

STATIC = Path(__file__).with_name("static")
GALLERY = {
    "blog_banner.png": ("Blog 横幅", "Editorial product illustration for the Blog."),
    "pdp_image.png": ("PDP 主图", "Studio product illustration for the detail page."),
    "comparison_v1_vs_v2.png": (
        "V1 与 V2 对比",
        "The first and revised Blog and PDP illustrations arranged side by side.",
    ),
}
PREVIEW = MarkdownIt("commonmark", {"html": False}).disable("image")
LOG = logging.getLogger(__name__)


class RunRequest(Record):
    scenario: Preset = "luma-normal"
    mock: bool = True
    use_json_word_count: bool = False


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, allow_nan=False)}\n\n"


def _web_result(result: RunResult) -> dict:
    files = result.artifacts
    return {
        "qa": result.qa.model_dump(mode="json"),
        "outline": result.outline.model_dump(mode="json"),
        "comparisons": [item.model_dump(mode="json") for item in result.comparisons],
        "product": {
            "name": result.source.name,
            "category": result.source.category,
            "product_path": result.source.product_path,
            "blog_words": result.source.blog_words,
        },
        "artifacts": files,
        "preview": {name: PREVIEW.render(files[f"{name}.md"]) for name in ("blog", "pdp")} if files else {},
    }


async def _stream(request: RunRequest, data_dir: Path) -> AsyncIterator[str]:
    loop = asyncio.get_running_loop()
    messages: asyncio.Queue[tuple[str, dict]] = asyncio.Queue()
    stopped = Event()

    def post(event: str, data: dict) -> None:
        if not stopped.is_set():
            loop.call_soon_threadsafe(messages.put_nowait, (event, data))

    def observe(event: NodeEvent) -> None:
        post("node", event.model_dump(mode="json", exclude_none=True))

    def work() -> None:
        try:
            example = EXAMPLES[request.scenario]
            raw, extra = read_input(data_dir / example.file, example.case)
            result = run_workflow(
                raw, mock=request.mock, use_json_word_count=request.use_json_word_count,
                user_extra_request=extra, on_event=observe, cancelled=stopped.is_set,
            )
            post("result", _web_result(result))
        except RunCancelled:
            return
        except LLMError as error:
            post("run_error", {"message": str(error)})
        except (ValidationError, OSError, ValueError):
            post("run_error", {"message": "无法读取或校验当前示例的商品数据。"})
        # Always send a terminal event. Provider errors can contain private response details.
        except Exception as error:  # noqa: BLE001
            LOG.error("Workflow failed: %s", type(error).__name__)
            post("run_error", {"message": "工作流执行失败，请查看服务日志。"})

    worker = asyncio.create_task(asyncio.to_thread(work))
    try:
        yield _sse("run", {"scenario": request.scenario, "mock": request.mock})
        while True:
            try:
                name, data = await asyncio.wait_for(messages.get(), timeout=12)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
                continue
            yield _sse(name, data)
            if name in {"result", "run_error"}:
                break
    finally:
        stopped.set()
        if not worker.done():
            worker.cancel()


def create_app(data_dir: Path = DATA_DIR, images_dir: Path = ROOT / "deliverables" / "images") -> FastAPI:
    app = FastAPI(title="Trendee AIGC", description="Run and inspect the GEO publishing workflow.")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC / "index.html", headers={
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; "
                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            "X-Content-Type-Options": "nosniff",
        })

    @app.get("/api/config")
    def config():
        return {
            "examples": [
                {"id": key, "label": example.label, "description": example.description}
                for key, example in EXAMPLES.items()
            ],
            "live_configured": live_configured(),
            "nodes": NODES,
        }

    @app.post("/api/runs", response_class=StreamingResponse)
    async def run(request: RunRequest):
        if not request.mock and not live_configured():
            raise HTTPException(409, detail="实时模型尚未配置。请使用离线 Mock。")
        return StreamingResponse(_stream(request, data_dir), media_type="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        })

    @app.get("/api/gallery")
    def gallery():
        captions = {}
        try:
            manifest = json.loads((images_dir / "prompts.json").read_bytes())
            captions = {
                shot["output_file"]: (shot["alt_text"], shot["caption"])
                for shot in manifest["shots"]
                if isinstance(shot.get("alt_text"), str) and isinstance(shot.get("caption"), str)
            }
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
        assets = []
        for name, (label, fallback_alt) in GALLERY.items():
            if (images_dir / name).is_file():
                alt, caption = captions.get(name, (fallback_alt, ""))
                assets.append({"label": label, "alt": alt, "caption": caption, "url": f"/api/gallery/{name}"})
        return assets

    @app.get("/api/gallery/{name}", response_class=FileResponse)
    def asset(name: str):
        if name not in GALLERY or not (images_dir / name).is_file():
            raise HTTPException(404)
        return FileResponse(images_dir / name, media_type="image/png")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


app = create_app()
