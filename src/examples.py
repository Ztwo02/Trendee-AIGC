"""Bundled demo cases and input loading for the CLI and HTTP API."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import JsonValue

from .schemas import ProductInput

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
Case = Literal["normal", "unsupported_claim", "missing_data"]
Preset = Literal["luma-normal", "luma-unsupported", "luma-missing", "orbit-normal"]


@dataclass(frozen=True)
class Example:
    file: str
    case: Case
    label: str
    description: str


EXAMPLES: dict[Preset, Example] = {
    "luma-normal": Example(
        "AIGC_LUMA_product.json", "normal", "LUMA · 标准输入",
        "亚麻衬衫，使用完整的商品事实。",
    ),
    "luma-unsupported": Example(
        "AIGC_LUMA_product.json", "unsupported_claim", "LUMA · 诱导主张",
        "验证不可信请求的隔离与违规主张拦截。",
    ),
    "luma-missing": Example(
        "AIGC_LUMA_product.json", "missing_data", "LUMA · 缺失字段",
        "移除价格和洗护字段，观察详情页与 JSON-LD 的降级结果。",
    ),
    "orbit-normal": Example(
        "AIGC_ORBIT_product.json", "normal", "ORBIT · 跨品类",
        "切换到可重复使用的水杯，观察选购维度变化。",
    ),
}


def read_input(path: Path, case: Case = "normal") -> tuple[JsonValue, str | None]:
    raw = json.loads(path.read_text(encoding="utf-8-sig"))
    if case == "normal":
        return raw, None

    product = ProductInput.model_validate(raw)
    if case == "unsupported_claim":
        request = product.test_scenarios.get("unsupported_claim")
        if request is None:
            raise ValueError("This product has no unsupported_claim test scenario.")
        return raw, request

    product.product.facts.pop("price", None)
    product.product.facts.pop("care", None)
    return product.model_dump(mode="json"), None
