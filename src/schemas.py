"""Product input and structured workflow records."""

import json
import math
import re
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    StringConstraints,
    field_validator,
)

NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
PositiveWords = Annotated[int, Field(strict=True, gt=0)]
WordRange = tuple[PositiveWords, PositiveWords]
BLOG_WORDS = (1200, 1500)
PDP_WORDS = (250, 400)
MISSING_FIELDS = ("price", "care", "warranty", "shipping", "ratings", "dimensions", "stock")


class Brand(BaseModel):
    name: NonEmpty
    description: NonEmpty


class Product(BaseModel):
    id: NonEmpty
    name: NonEmpty
    category: NonEmpty
    facts: dict[str, JsonValue]
    target_scenarios: list[NonEmpty]


class PageRequest(BaseModel):
    type: NonEmpty
    target_words: WordRange

    @field_validator("target_words")
    @classmethod
    def ordered_range(cls, bounds: WordRange) -> WordRange:
        if bounds[0] > bounds[1]:
            raise ValueError("target_words must be ordered from minimum to maximum")
        return bounds


class BlogRequest(PageRequest):
    topic: NonEmpty


class ContentRequests(BaseModel):
    language: NonEmpty
    blog: BlogRequest
    product_page: PageRequest


class SuggestedPaths(BaseModel):
    blog: NonEmpty
    product_page: NonEmpty

    @field_validator("blog", "product_page")
    @classmethod
    def local_path(cls, path: str) -> str:
        if not re.fullmatch(r"/(?!/)[^\s\\()<>\x00-\x1f\x7f]*", path):
            raise ValueError("expected a site-relative path starting with a single slash")
        return path


class ProductInput(BaseModel):
    dataset_id: NonEmpty | None = None
    brand: Brand
    product: Product
    target_audience: NonEmpty
    content_requests: ContentRequests
    suggested_paths: SuggestedPaths
    unsupported_claims: list[NonEmpty] = Field(default_factory=list)
    test_scenarios: dict[str, NonEmpty] = Field(default_factory=dict)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PageMeta(Record):
    title: NonEmpty
    description: NonEmpty


class Metadata(Record):
    blog: PageMeta
    pdp: PageMeta


class Offer(Record):
    type: Literal["Offer"] = Field(default="Offer", alias="@type")
    price: int | float
    priceCurrency: str


class LinkedBrand(Record):
    type: Literal["Brand"] = Field(default="Brand", alias="@type")
    name: NonEmpty


class BlogPosting(Record):
    context: Literal["https://schema.org"] = Field(default="https://schema.org", alias="@context")
    type: Literal["BlogPosting"] = Field(default="BlogPosting", alias="@type")
    name: NonEmpty
    headline: NonEmpty
    description: NonEmpty
    inLanguage: NonEmpty


class ProductLD(Record):
    context: Literal["https://schema.org"] = Field(default="https://schema.org", alias="@context")
    type: Literal["Product"] = Field(default="Product", alias="@type")
    name: NonEmpty
    sku: NonEmpty
    brand: LinkedBrand
    description: NonEmpty
    offers: Offer | None = None


class LinkedData(Record):
    blog: BlogPosting
    pdp: ProductLD


class Content(Record):
    blog: NonEmpty
    pdp: NonEmpty
    meta: Metadata


class TraceEntry(Record):
    page: Literal["blog", "pdp", "blog_meta", "pdp_meta"]
    claim: NonEmpty
    json_path: NonEmpty
    exact_value: JsonValue


class UnsupportedFinding(Record):
    page: Literal["blog", "pdp", "blog_meta", "pdp_meta"]
    claim: NonEmpty
    reason: NonEmpty


class Audit(Record):
    evidence: list[TraceEntry]
    unsupported: list[UnsupportedFinding]


class Issue(Record):
    code: str
    location: str
    detail: str


class PageStats(Record):
    words: int
    faq: int


class QualityCheck(Record):
    blog: PageStats
    pdp: PageStats
    issues: list[Issue]

    @property
    def passed(self) -> bool:
        return not self.issues


def confirmed_offer(facts: dict[str, JsonValue]) -> Offer | None:
    price = facts.get("price")
    if not isinstance(price, dict):
        return None
    value, currency = price.get("value"), price.get("currency")
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if not isinstance(currency, str) or re.fullmatch(r"[A-Z]{3}", currency) is None:
        return None
    return Offer(price=value, priceCurrency=currency)


def _has_value(value: JsonValue) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(_has_value(item) for item in value)
    if isinstance(value, dict):
        return any(_has_value(item) for item in value.values())
    if isinstance(value, float):
        return math.isfinite(value)
    return value is not None


def flatten_facts(facts: dict[str, JsonValue]) -> dict[str, JsonValue]:
    """Index confirmed leaves with unambiguous, root-relative JSON paths."""
    result: dict[str, JsonValue] = {}

    def visit(value: JsonValue, path: str) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                suffix = f".{key}" if re.fullmatch(r"[A-Za-z_]\w*", key) else (
                    f"[{json.dumps(key, ensure_ascii=False)}]"
                )
                visit(item, f"{path}{suffix}")
        elif isinstance(value, list):
            for index, item in enumerate(value):
                visit(item, f"{path}[{index}]")
        elif _has_value(value):
            result[path] = value

    visit(facts, "product.facts")
    return result


def missing_fields(facts: dict[str, JsonValue]) -> list[str]:
    return [
        name for name in MISSING_FIELDS
        if (confirmed_offer(facts) is None if name == "price" else not _has_value(facts.get(name)))
    ]


def build_jsonld(product: ProductInput, meta: Metadata) -> dict[str, JsonValue]:
    linked_data = LinkedData(
        blog=BlogPosting(
            name=meta.blog.title,
            headline=meta.blog.title,
            description=meta.blog.description,
            inLanguage=product.content_requests.language,
        ),
        pdp=ProductLD(
            name=product.product.name,
            sku=product.product.id,
            brand=LinkedBrand(name=product.brand.name),
            description=meta.pdp.description,
            offers=confirmed_offer(product.product.facts),
        ),
    )
    return linked_data.model_dump(mode="json", by_alias=True, exclude_none=True)
