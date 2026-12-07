"""Render the confirmed attributes that can be quoted verbatim in the PDP."""

import html
import json
import re
from collections import defaultdict

from pydantic import JsonValue

from .prompts import SourceContext
from .schemas import TraceEntry

FACT_ROOT = "product.facts"
FIRST_KEY = re.compile(r'\.([A-Za-z_]\w*)|\[("(?:\\.|[^"\\])*")\]')


def markdown_value(text: str) -> str:
    return re.sub(r"([\\*_#\[\]\x60])", r"\\\1", html.escape(" ".join(text.split()), quote=False))


def fact_groups(source: SourceContext) -> dict[str, list[tuple[str, JsonValue]]]:
    groups: dict[str, list[tuple[str, JsonValue]]] = defaultdict(list)
    for path, value in source.confirmed_facts.items():
        match = FIRST_KEY.match(path[len(FACT_ROOT):])
        if match is not None:
            key = match[1] if match[1] is not None else json.loads(match[2])
            groups[key].append((path, value))
    return dict(groups)


def fact_label(key: str) -> str:
    return " ".join(key.replace("_", " ").replace("-", " ").split()).capitalize() or "Catalog detail"


def _value(value: JsonValue) -> str:
    return markdown_value(value) if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def fact_lines(source: SourceContext) -> list[tuple[str, list[tuple[str, JsonValue]]]]:
    lines = []
    for key, entries in fact_groups(source).items():
        if key == "price":
            amount_path, currency_path = f"{FACT_ROOT}.price.value", f"{FACT_ROOT}.price.currency"
            amount, currency = source.confirmed_facts[amount_path], source.confirmed_facts[currency_path]
            entries = [(amount_path, amount), (currency_path, currency)]
            phrase = f"{_value(amount)} {_value(currency)}"
        else:
            phrase = ", ".join(_value(value) for _, value in entries)
        lines.append((f"{markdown_value(fact_label(key))}: {phrase}", entries))
    return lines[:9]


def catalog_trace(source: SourceContext) -> list[TraceEntry]:
    return [
        TraceEntry(page="pdp", claim=line, json_path=path, exact_value=value)
        for line, entries in fact_lines(source) for path, value in entries
    ]


def suggested_use(source: SourceContext, index: int) -> str:
    return markdown_value(source.scenarios[index % len(source.scenarios)]) if source.scenarios else "everyday use"


def render_product_page(source: SourceContext, introduction: str) -> str:
    name = markdown_value(source.name)
    scenario = suggested_use(source, 0)
    alternatives = ", ".join(markdown_value(item) for item in source.scenarios) or "your intended routine"
    evidence = "\n".join(f"- {line}" for line, _ in fact_lines(source))
    return (
        f"# {name}\n\n{introduction}\n\n"
        "## Confirmed product details\n\n"
        f"{name} is listed by {markdown_value(source.brand)}. Use the details below to check how the "
        "listing matches the specifications that matter to you. The list reflects the catalog entry.\n\n"
        f"{evidence}\n\n"
        "## Suggested uses\n\n"
        f"The catalog suggests {alternatives}. Start with the situation closest to yours. "
        "Consider the confirmed details in that setting and decide which of them would affect your "
        "choice. If a detail you need is missing from the listing, keep that question open.\n\n"
        "## FAQ\n\n"
        "### Which uses does the catalog suggest?\n\n"
        f"The listing includes {scenario} among its suggested uses. Select the setting you expect "
        "most often and compare the specifications above with your own requirements.\n\n"
        "### Where can I find the confirmed specifications?\n\n"
        "The product details section brings the catalog attributes together. Compare the "
        "listed values with your own requirements before selecting the product. Keep the "
        "original wording when sharing a specification with someone else. If you are comparing "
        "several options, record the matching catalog fields together so the differences are clear.\n\n"
        "### What should I check before deciding?\n\n"
        "Think about the conditions you plan to use the item in and review the confirmed details "
        "that matter there. If your decision depends on a detail that is absent, confirm it "
        "before buying. Keep those questions separate from attributes already listed on the page."
    )
