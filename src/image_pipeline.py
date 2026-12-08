"""Build catalog-driven image briefs and publish watermarked image variants."""

import argparse
import base64
import hashlib
import io
import json
import os
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import urlsplit

import httpx
import openai
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError
from pydantic import Field, JsonValue

from .examples import DATA_DIR, ROOT
from .llm_client import LLMError
from .schemas import NonEmpty, ProductInput, Record

Purpose = Literal["blog_banner", "pdp_image"]
Variant = Literal["v1", "v2"]
VARIANTS: tuple[Variant, ...] = ("v1", "v2")
BRIEFS = DATA_DIR / "shot_briefs.json"
IMAGES_DIR = ROOT / "deliverables" / "images"
FONT = Path(__file__).with_name("assets") / "fonts" / "TrendeeWatermark.ttf"
WATERMARK = "AI Visual Illustration | AI视觉示意"
COMPARISON = "comparison_v1_vs_v2.png"
MAX_IMAGE_BYTES = 32 * 1024 * 1024


@dataclass(frozen=True)
class Placement:
    aspect_ratio: str
    final_size: tuple[int, int]
    api_size: str
    label: str


PLACEMENTS: dict[Purpose, Placement] = {
    "blog_banner": Placement("16:9", (1536, 864), "1536x1024", "Blog 横幅 / Blog banner"),
    "pdp_image": Placement("1:1", (1024, 1024), "1024x1024", "PDP 主图 / Product detail"),
}


class ShotBrief(Record):
    scene: NonEmpty
    framing: NonEmpty
    style: NonEmpty
    visible_facts: list[str]
    color_slot: int = Field(ge=0)
    color: NonEmpty | None = None
    seed: int = Field(ge=0)
    caption: NonEmpty
    alt_text: NonEmpty
    v1: NonEmpty
    v2: NonEmpty
    diagnosis: NonEmpty
    negative_prompt: NonEmpty


class BriefBook(Record):
    defaults: dict[Purpose, dict[str, JsonValue]]
    categories: dict[str, dict[Purpose, dict[str, JsonValue]]] = Field(default_factory=dict)
    products: dict[str, dict[Purpose, dict[str, JsonValue]]] = Field(default_factory=dict)


class VariantPrompt(Record):
    raw_filename: NonEmpty
    prompt: NonEmpty


class Shot(Record):
    purpose: Purpose
    output_file: NonEmpty
    color: NonEmpty | None
    aspect_ratio: str
    final_size: tuple[int, int]
    api_size: str
    recommended_seed: int
    style: NonEmpty
    negative_prompt: NonEmpty
    caption: NonEmpty
    alt_text: NonEmpty
    diagnosis: NonEmpty
    correction: NonEmpty
    variants: dict[Variant, VariantPrompt]


class ImagePlan(Record):
    sku: NonEmpty
    product: NonEmpty
    category: NonEmpty
    shots: list[Shot]


class GenerationNote(Record):
    prompt: NonEmpty | None = None
    reference: NonEmpty | None = None
    observation: NonEmpty | None = None
    applied_seed: int | None = Field(default=None, ge=0)
    request_size: NonEmpty | None = None


class GenerationLog(Record):
    tool: NonEmpty = "Manual image tool (unspecified)"
    model: NonEmpty | None = None
    versions: dict[str, GenerationNote] = Field(default_factory=dict)


@dataclass(frozen=True)
class RawImage:
    filename: str
    data: bytes


def _color(facts: dict[str, JsonValue], brief: ShotBrief) -> str | None:
    values = facts.get("colors") or facts.get("color")
    if isinstance(values, str):
        values = [values]
    choices = [
        value.strip() for value in values if isinstance(value, str) and value.strip()
    ] if isinstance(values, list) else []
    if brief.color is not None:
        match = next((value for value in choices if value.casefold() == brief.color.casefold()), None)
        if match is None:
            raise ValueError(f"Shot color {brief.color!r} is absent from the catalog colors.")
        return match
    return choices[min(brief.color_slot, len(choices) - 1)] if choices else None


def build_image_plan(product: ProductInput, book: BriefBook) -> ImagePlan:
    catalog = product.product
    facts = catalog.facts
    category = catalog.category.split("/", 1)[0].casefold()
    if set(book.defaults) != set(PLACEMENTS):
        raise ValueError("Shot briefs must define both blog_banner and pdp_image defaults.")
    display, shots = f"{product.brand.name} {catalog.name}", []
    for purpose, placement in PLACEMENTS.items():
        brief = ShotBrief.model_validate({
            **book.defaults[purpose],
            **book.categories.get(category, {}).get(purpose, {}),
            **book.products.get(catalog.id, {}).get(purpose, {}),
        })
        color = _color(facts, brief)
        item = f"{color} {display}" if color else display
        visible = "\n".join(
            f"- {key.replace('_', ' ')}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}"
            for key in brief.visible_facts if (value := facts.get(key)) is not None and value != ""
        )
        lines = [
            f"Asset type: {placement.label.split(' / ')[1]} ({placement.aspect_ratio}).",
            f"Scene: {brief.scene}",
            f"Subject: {item}. Catalog category: {catalog.category}.",
        ]
        if catalog.target_scenarios:
            lines.append(f"Confirmed suggested uses: {', '.join(catalog.target_scenarios)}.")
        if visible:
            lines.append(f"Confirmed appearance and product details:\n{visible}")
        lines.extend((
            f"Style: {brief.style}",
            f"Framing: {brief.framing}",
            "Use the catalog values as factual constraints. Leave text and labeling for post-processing.",
        ))
        seed_bytes = hashlib.sha256(f"{catalog.id}/{purpose}".encode()).digest()[:4]
        seed = (brief.seed + int.from_bytes(seed_bytes, "big")) % (2**31)
        variants = {
            version: VariantPrompt(
                raw_filename=f"{purpose}_{version}.png",
                prompt="\n".join((*lines, f"Version direction: {getattr(brief, version)}")),
            )
            for version in VARIANTS
        }
        fields = {"item": item, "name": catalog.name, "brand": product.brand.name, "color": color or ""}
        try:
            caption, alt = brief.caption.format_map(fields), brief.alt_text.format_map(fields)
        except KeyError as error:
            raise ValueError(f"Unknown placeholder in shot caption or alt text: {error}") from None
        shots.append(Shot(
            purpose=purpose, output_file=f"{purpose}.png", color=color, aspect_ratio=placement.aspect_ratio,
            final_size=placement.final_size, api_size=placement.api_size, recommended_seed=seed,
            style=brief.style, negative_prompt=brief.negative_prompt, caption=caption, alt_text=alt,
            diagnosis=brief.diagnosis, correction=brief.v2, variants=variants,
        ))
    return ImagePlan(sku=catalog.id, product=display, category=catalog.category, shots=shots)


def _variant_key(shot: Shot, version: Variant) -> str:
    return f"{shot.purpose}_{version}"


def _request_prompt(shot: Shot, version: Variant) -> str:
    return f"{shot.variants[version].prompt}\nAvoid: {shot.negative_prompt}."


def read_manual_images(plan: ImagePlan, raw_dir: Path) -> dict[str, RawImage]:
    images, missing = {}, []
    for shot in plan.shots:
        for version in VARIANTS:
            key = _variant_key(shot, version)
            candidates = [
                raw_dir / f"{key}{extension}" for extension in (".png", ".jpg", ".jpeg", ".webp")
                if (raw_dir / f"{key}{extension}").is_file()
            ]
            if len(candidates) > 1:
                raise ValueError(f"More than one raw file matches {key}. Keep one image per version.")
            if candidates:
                source = candidates[0]
                if source.stat().st_size > MAX_IMAGE_BYTES:
                    raise ValueError(f"Raw image exceeds 32 MiB: {source.name}")
                images[key] = RawImage(source.name, source.read_bytes())
            else:
                missing.append(shot.variants[version].raw_filename)
    if images and missing:
        raise ValueError(f"Incomplete raw image set in {raw_dir}. Missing: {', '.join(missing)}")
    return images


def _decode_api_image(image) -> bytes:
    if image.b64_json:
        if len(image.b64_json) > (MAX_IMAGE_BYTES * 4 // 3 + 4):
            raise LLMError("Image provider returned an image larger than 32 MiB.")
        try:
            return base64.b64decode(image.b64_json, validate=True)
        except ValueError:
            raise LLMError("Image provider returned invalid base64 image data.") from None
    if image.url and urlsplit(image.url).scheme == "https":
        try:
            with httpx.stream("GET", image.url, timeout=60) as response:
                response.raise_for_status()
                payload = bytearray()
                for chunk in response.iter_bytes():
                    payload.extend(chunk)
                    if len(payload) > MAX_IMAGE_BYTES:
                        raise LLMError("Image provider returned an image larger than 32 MiB.")
                return bytes(payload)
        except httpx.HTTPError:
            raise LLMError("Could not retrieve the HTTPS image returned by the provider.") from None
    raise LLMError("Image provider returned neither base64 image data nor an HTTPS image URL.")


def generate_api_images(plan: ImagePlan) -> tuple[dict[str, RawImage], GenerationLog]:
    load_dotenv(Path(".env"), override=False)
    key = os.getenv("IMAGE_API_KEY", "").strip()
    if not key:
        raise LLMError("Set IMAGE_API_KEY to use image API mode.")
    model = os.getenv("IMAGE_MODEL", "").strip() or "gpt-image-1"
    base_url = os.getenv("IMAGE_BASE_URL", "").strip() or "https://api.openai.com/v1"
    log = GenerationLog(tool="OpenAI-compatible Images API", model=model)
    images = {}
    with openai.OpenAI(base_url=base_url, api_key=key, timeout=180, max_retries=2) as client:
        for shot in plan.shots:
            for version in VARIANTS:
                variant = shot.variants[version]
                name = _variant_key(shot, version)
                prompt = _request_prompt(shot, version)
                try:
                    response = client.images.generate(model=model, prompt=prompt, size=shot.api_size, n=1)
                except openai.APIStatusError as error:
                    raise LLMError(f"Image provider returned HTTP {error.status_code} for {name}.") from None
                except openai.OpenAIError:
                    raise LLMError(f"Image provider request failed for {name}.") from None
                if not response.data:
                    raise LLMError(f"Image provider returned no output for {name}.")
                images[name] = RawImage(variant.raw_filename, _decode_api_image(response.data[0]))
                log.versions[name] = GenerationNote(prompt=prompt, request_size=shot.api_size)
    return images, log


def watermark(source: Image.Image) -> Image.Image:
    base = source.convert("RGBA")
    width, height = base.size
    margin = max(3, round(min(width, height) * 0.023))
    pad_x, pad_y = max(3, round(margin * 0.64)), max(2, round(margin * 0.42))
    overlay = Image.new("RGBA", base.size)
    draw = ImageDraw.Draw(overlay)
    size = max(6, round(min(width, height) * 0.027))
    font = ImageFont.truetype(FONT, size=size)
    left, top, right, bottom = draw.textbbox((0, 0), WATERMARK, font=font)
    available = width - 2 * (margin + pad_x)
    if right - left > available:
        size = max(1, int(size * available / (right - left)))
        font = ImageFont.truetype(FONT, size=size)
        left, top, right, bottom = draw.textbbox((0, 0), WATERMARK, font=font)
    x1, y1 = width - margin, height - margin
    x0, y0 = x1 - (right - left) - 2 * pad_x, y1 - (bottom - top) - 2 * pad_y
    draw.rounded_rectangle((x0, y0, x1, y1), radius=pad_y, fill=(14, 25, 41, 182))
    draw.text((x0 + pad_x - left, y0 + pad_y - top), WATERMARK, fill="white", font=font)
    return Image.alpha_composite(base, overlay).convert("RGB")


def _comparison(plan: ImagePlan, images: dict[str, Image.Image]) -> Image.Image:
    margin, gap, panel_width = 34, 22, 640
    row_heights = [round(panel_width * shot.final_size[1] / shot.final_size[0]) for shot in plan.shots]
    header, row_label, row_end = 72, 36, 24
    height = header + sum(row_heights) + (row_label + row_end) * len(row_heights) + 10
    canvas = Image.new("RGB", (2 * (panel_width + margin) + gap, height), "#F0F3F8")
    draw = ImageDraw.Draw(canvas)
    header_font = ImageFont.truetype(FONT, size=26)
    label_font = ImageFont.truetype(FONT, size=18)
    x_values = (margin, margin + panel_width + gap)
    for x, label in zip(x_values, ("V1 初版 / First pass", "V2 修订 / Revised"), strict=True):
        draw.text((x, 22), label, fill="#17263F", font=header_font)
    y = header
    for shot, cell_height in zip(plan.shots, row_heights, strict=True):
        draw.text((margin, y), PLACEMENTS[shot.purpose].label, fill="#263D5D", font=label_font)
        y += row_label
        for x, version in zip(x_values, VARIANTS, strict=True):
            cell = images[_variant_key(shot, version)].resize(
                (panel_width, cell_height), Image.Resampling.LANCZOS
            )
            canvas.paste(cell, (x, y))
        y += cell_height + row_end
    return canvas


def _images(
    plan: ImagePlan, raw: dict[str, RawImage],
) -> tuple[dict[str, Image.Image], dict[str, dict[str, JsonValue]]]:
    images, sources = {}, {}
    for shot in plan.shots:
        for version in VARIANTS:
            key = _variant_key(shot, version)
            asset = raw[key]
            try:
                with Image.open(io.BytesIO(asset.data)) as opened:
                    source = ImageOps.exif_transpose(opened).convert("RGB")
            except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
                raise ValueError(f"Could not decode image {asset.filename}.") from None
            fitted = ImageOps.fit(source, shot.final_size, method=Image.Resampling.LANCZOS)
            images[key] = watermark(fitted)
            sources[key] = {
                "filename": asset.filename, "size": list(source.size),
                "sha256": hashlib.sha256(asset.data).hexdigest(),
            }
    return images, sources


def _metadata(
    plan: ImagePlan, log: GenerationLog, sources: dict[str, dict[str, JsonValue]],
) -> str:
    state = "已渲染并归档 V2 成图及 V1/V2 对照。" if sources else "已导出镜头规格，等待四张原图。"
    tool = f"生成工具为 {log.tool}。"
    model = f"模型为 {log.model}。" if log.model else "模型版本以生成工具记录为准。"
    links = "[结构化 Prompt 与参数](prompts.json)"
    if sources:
        links += f" · [V1/V2 对比图]({COMPARISON})"
    lines = [
        f"# {plan.product} 图片交付", "", state, "", tool + model,
        "", f"每张成图保留右下角半透明标注 **{WATERMARK}**。两个版本的建议 Seed 相同，实际使用值按工具记录。",
        "", links,
    ]
    for shot in plan.shots:
        label = PLACEMENTS[shot.purpose].label
        width, height = shot.final_size
        lines.extend((
            "", f"## {label}", "",
            f"- 画幅 {shot.aspect_ratio}，成图 {width}×{height}。建议 Seed 为 {shot.recommended_seed}。",
            f"- Style · {shot.style}",
            f"- Caption · {shot.caption}",
            f"- Alt text · {shot.alt_text}",
            f"- V1 诊断 · {shot.diagnosis}",
            f"- V2 改进 · {shot.correction}",
        ))
        if sources:
            lines.append(f"- [带水印的 V2 成图]({shot.output_file})")
        for version in VARIANTS:
            name = _variant_key(shot, version)
            note = log.versions.get(name, GenerationNote())
            lines.extend(("", f"### {version.upper()} Prompt", ""))
            if name in sources:
                source = sources[name]
                size = source["size"]
                lines.append(f"- 原图 `{source['filename']}` · {size[0]}×{size[1]} · SHA-256 `{source['sha256']}`")
            if note.reference:
                lines.append(f"- 输入参考 · {note.reference}")
            if note.request_size:
                lines.append(f"- API 请求尺寸 · {note.request_size}")
            if note.observation:
                lines.append(f"- 实际画面观察 · {note.observation}")
            seed = f"`{note.applied_seed}`" if note.applied_seed is not None else "生成工具未报告"
            lines.extend((
                f"- 实际 Seed · {seed}", "", "~~~text",
                note.prompt or _request_prompt(shot, version), "~~~", "",
            ))
    return "\n".join(lines).rstrip() + "\n"


def publish_images(plan: ImagePlan, output: Path, log: GenerationLog, raw: dict[str, RawImage]) -> None:
    finished = [output / shot.output_file for shot in plan.shots] + [output / COMPARISON]
    if not raw and any(path.exists() for path in finished):
        raise ValueError("This folder contains a rendered gallery. Export briefs to a separate --output folder.")
    output.mkdir(parents=True, exist_ok=True)
    images, sources = _images(plan, raw) if raw else ({}, {})
    data = {
        **plan.model_dump(mode="json"),
        "watermark": WATERMARK,
        "generation": log.model_dump(mode="json", exclude_none=True),
        "sources": sources,
    }
    with TemporaryDirectory(dir=output, prefix=".images-") as temporary:
        staging = Path(temporary)
        if images:
            for shot in plan.shots:
                images[_variant_key(shot, "v2")].save(staging / shot.output_file, optimize=True)
            _comparison(plan, images).save(staging / COMPARISON, optimize=True)
        (staging / "prompts.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n",
        )
        (staging / "metadata.md").write_text(_metadata(plan, log, sources), encoding="utf-8", newline="\n")
        for file in sorted(staging.iterdir(), key=lambda item: item.name == "metadata.md"):
            file.replace(output / file.name)


def _command(args: argparse.Namespace) -> int:
    product = ProductInput.model_validate_json(args.input.read_bytes())
    plan = build_image_plan(product, BriefBook.model_validate_json(args.shot_briefs.read_bytes()))
    raw_dir = args.raw_dir or args.output / "raw"
    if args.mode == "api":
        raw, log = generate_api_images(plan)
    else:
        raw = read_manual_images(plan, raw_dir)
        log = GenerationLog.model_validate_json(args.generation_log.read_bytes()) if args.generation_log else GenerationLog()
    publish_images(plan, args.output, log, raw)
    if args.mode == "api":
        raw_dir.mkdir(parents=True, exist_ok=True)
        for image in raw.values():
            (raw_dir / image.filename).write_bytes(image.data)
    if not raw:
        print(f"Prompts exported. Place the four raw images in {raw_dir.resolve()}.")
    print((args.output / "metadata.md").resolve())
    return 0


def configure_images(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("input", type=Path, help="Product JSON input.")
    parser.add_argument("--mode", choices=("manual", "api"), default="manual")
    parser.add_argument("--output", type=Path, default=IMAGES_DIR, help="Gallery output directory.")
    parser.add_argument("--raw-dir", type=Path, help="Raw image directory. Defaults to raw/ under the output.")
    parser.add_argument("--shot-briefs", type=Path, default=BRIEFS, help="Layered shot-brief JSON.")
    parser.add_argument("--generation-log", type=Path, help="Optional manual tool and version records.")
    parser.set_defaults(run=_command)
