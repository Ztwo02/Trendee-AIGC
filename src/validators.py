"""Deterministic GEO checks and verification of paths returned by the fact auditor."""

import json
import re
import unicodedata

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pydantic import JsonValue

from .schemas import (
    PDP_WORDS,
    Audit,
    Content,
    Issue,
    PageStats,
    ProductInput,
    QualityCheck,
    TraceEntry,
    UnsupportedFinding,
    WordRange,
    build_jsonld,
    missing_fields,
)

MARKDOWN = MarkdownIt("commonmark")
WORD = re.compile(r"[^\W_]+(?:[’'\-][^\W_]+)*", re.UNICODE)
NUMBER = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?:%)?")
FAQ = re.compile(r"^(?:faqs?|frequently asked questions)(?:\s*[:–-].*)?$", re.IGNORECASE)
AI_PHRASES = (
    "elevate", "delve", "tapestry", "game changer", "seamlessly",
    "in today's fast paced world", "look no further", "unlock the potential",
)

# These patterns are activated by the input blacklist, independent of category.
CLAIM_VARIANTS = {
    "wrinkle free": r"\b(?:wrinkle[\s-]*(?:resistant|proof|free)|resists?\s+wrinkles)\b",
    "uv protection": (
        r"\b(?:uv[\s-]*protect\w*|(?:blocks?|shields?|protects?)(?:\s+\w+){0,3}\s+uv"
        r"|upf[\s-]*\d+)\b"
    ),
    "free returns": (
        r"\b(?:(?:free|no[\s-]*cost|complimentary)\s+"
        r"(?:\d+[\s-]*(?:day|week|month)s?[\s-]+)?returns?"
        r"|return\s+(?:\w+\s+){0,3}for\s+free)\b"
    ),
    "stock availability": (
        r"\b(?:in[\s-]+stock|out\s+of\s+stock|sold\s+out|available\s+now"
        r"|currently\s+available|(?:only\s+)?\d+\s+(?:units?\s+)?left|limited\s+stock)\b"
    ),
    "ratings reviews": (
        r"\b(?:[0-5](?:\.\d+)?[\s-]*(?:stars?|/\s*5|out of 5)"
        r"|\d[\d,]*\s+(?:customer\s+|verified\s+)?reviews?|rated\s+[0-5])\b|[⭐★]"
    ),
    "verified reviews": (
        r"\b(?:verified\s+(?:\w+\s+){0,2}(?:reviews?|buyers?|purchases?)"
        r"|\d[\d,]*\s+(?:customer\s+)?reviews?|[0-5](?:\.\d+)?[\s-]*stars?)\b|[⭐★]"
    ),
    "exact dimensions": (
        r"\b\d+(?:[.,]\d+)?\s*[- ]?\s*(?:mm|cm|inches?|in\.|ft|feet|"
        r"millimeters?|centimeters?)\b|\b\d+(?:\.\d+)?(?:[″\"]|′′)"
    ),
    "certified sustainable": (
        r"\b(?:certifi\w*\s+(?:\w+\s+){0,2}sustainab\w*"
        r"|sustainab\w*\s+certifi\w*|eco[\s-]*certified)\b"
    ),
    "lifetime warranty": (
        r"\b(?:lifetime[\s-]+(?:\w+\s+){0,2}(?:warranty|guarantee)"
        r"|(?:warranty|guarantee)\s+(?:\w+\s+){0,2}for\s+life)\b"
    ),
    "leakproof": r"\b(?:leak[\s-]*(?:proof|resistant|free)|won't\s+leak|prevents?\s+leaks)\b",
    "dishwasher safe": r"\b(?:dishwasher[\s-]*(?:safe|proof)|safe\s+(?:in|for)\s+the\s+dishwasher)\b",
    "keeps drinks cold for 24 hours": (
        r"\b(?:cold|chill\w*)\s+(?:\w+\s+){0,4}(?:24[\s-]*(?:h(?:rs?)?|hours?)|all\s+day)\b"
        r"|\b24[\s-]*(?:h(?:rs?)?|hours?)\s+(?:of\s+)?(?:cold|chill\w*)\b"
    ),
    "bpa free certification": r"\b(?:bpa[\s-]*free|free\s+of\s+bpa|no\s+bpa)\b",
}
PRICE = re.compile(
    r"[$€£¥￥]\s*\d|\b(?:usd|eur|gbp|cny|jpy|aud|cad|hkd|inr)\s*\d"
    r"|\d\s*(?:usd|eur|gbp|cny|jpy|aud|cad|hkd|inr|dollars?|euros?)\b",
    re.IGNORECASE,
)
CARE = re.compile(
    r"\b(?:(?:machine|hand|gentle)[\s-]*wash\w*|wash\w*\s+(?:\w+\s+){0,3}"
    r"(?:cold|warm|hot|water|cycle)|(?:air|tumble|drip|line|hang)\s*-?\s*dry\w*"
    r"|dry[\s-]*clean\w*|dishwasher|(?:no|do not|avoid)\s+bleach)\b",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold().translate(str.maketrans({
        "’": "'", "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "−": "-",
        "\u00ad": None, "\u200b": None, "\u200c": None, "\u200d": None,
        "\u2060": None, "\ufeff": None,
    }))


def _phrase_pattern(phrase: str) -> str:
    words = re.findall(r"[\w']+", phrase)
    return r"(?<!\w)" + r"[\W_]*".join(re.escape(word) for word in words) + r"(?!\w)"


def scan_claims(text: str, unsupported_claims: list[str]) -> list[str]:
    normalized = _normalize(text)
    matches = []
    for claim in unsupported_claims:
        label = _normalize(claim)
        key = " ".join(re.findall(r"[\w']+", label))
        if not key:
            continue
        pattern = CLAIM_VARIANTS.get(key)
        if re.search(_phrase_pattern(label), normalized) or (
            pattern is not None and re.search(pattern, normalized)
        ):
            matches.append(claim)
    return matches


def scan_ai_phrases(text: str) -> list[str]:
    normalized = _normalize(text)
    return [
        phrase for phrase in AI_PHRASES
        if re.search(_phrase_pattern(phrase), normalized)
    ]


def _inline_text(token: Token) -> str:
    children = token.children or []
    return "".join(
        child.content if child.type in {"text", "code_inline", "image", "html_inline"} else
        " " if child.type in {"softbreak", "hardbreak"} else ""
        for child in children
    )


def _visible_text(tokens: list[Token]) -> str:
    return "\n".join(
        _inline_text(token) if token.type == "inline" else token.content
        for token in tokens if token.type in {"inline", "fence", "code_block", "html_block"}
    )


def visible_text(markdown: str) -> str:
    return _visible_text(MARKDOWN.parse(markdown))


def word_count(text: str) -> int:
    return len(WORD.findall(text))


def numeric_facts(text: str) -> set[str]:
    return set(NUMBER.findall(text))


def _inspect_page(
    markdown: str, page: str, bounds: WordRange, product_path: str
) -> tuple[PageStats, str, list[Issue]]:
    tokens = MARKDOWN.parse(markdown)
    headings = [
        (index, token.tag, _inline_text(tokens[index + 1]).strip())
        for index, token in enumerate(tokens) if token.type == "heading_open"
    ]
    in_faq = False
    questions: set[str] = set()
    visible = _visible_text(tokens)
    issues: list[Issue] = []

    def issue(code: str, detail: str) -> None:
        issues.append(Issue(code=code, location=page, detail=detail))

    for index, tag, label in headings:
        next_token = tokens[index + 3].type if index + 3 < len(tokens) else ""
        if tag in {"h1", "h2"}:
            in_faq = tag == "h2" and bool(FAQ.fullmatch(label))
        if page == "blog" and tag == "h2" and next_token != "paragraph_open":
            issue("direct_answer", f"Open the {label!r} section with a direct answer paragraph.")
        if in_faq and tag == "h3" and label.endswith("?") and next_token == "paragraph_open":
            questions.add(label.casefold())

    words = word_count(visible)
    if not bounds[0] <= words <= bounds[1]:
        issue("word_count", f"Found {words} words. Write {bounds[0]}–{bounds[1]} words.")
    if len(questions) < 3:
        issue("faq", "Use a ## FAQ section with at least three distinct ### questions and answers.")
    if not headings or headings[0][1] != "h1" or sum(h[1] == "h1" for h in headings) != 1:
        issue("heading", "Use a single H1 before the page sections.")
    if any(
        token.type == "html_block" or any(child.type == "html_inline" for child in token.children or [])
        for token in tokens
    ):
        issue("html", "Use Markdown without raw HTML.")
    if page == "blog":
        if sum(tag == "h2" for _, tag, _ in headings) < 4:
            issue("heading", "Use H2 headings for the main buying dimensions.")
        for position, (index, tag, label) in enumerate(headings):
            if tag == "h2" and "checklist" in label.casefold():
                end = headings[position + 1][0] if position + 1 < len(headings) else len(tokens)
                if any(token.type in {"bullet_list_open", "ordered_list_open"} for token in tokens[index:end]):
                    break
        else:
            issue("checklist", "Add an H2 buying checklist with a Markdown list.")
        if not any(
            child.type == "link_open" and child.attrGet("href") == product_path
            for token in tokens for child in token.children or []
        ):
            issue("internal_link", f"Add a link to {product_path}.")
    return PageStats(words=words, faq=len(questions)), visible, issues


def same_json(actual: JsonValue, expected: JsonValue) -> bool:
    return json.dumps(actual, sort_keys=True, ensure_ascii=False) == json.dumps(
        expected, sort_keys=True, ensure_ascii=False
    )


def quality_check(
    product: ProductInput,
    content: Content,
    linked_data: dict[str, JsonValue],
    blog_bounds: WordRange,
    *,
    polished: bool = False,
) -> QualityCheck:
    blog, blog_text, blog_issues = _inspect_page(
        content.blog, "blog", blog_bounds, product.suggested_paths.product_page
    )
    pdp, pdp_text, pdp_issues = _inspect_page(
        content.pdp, "pdp", PDP_WORDS, product.suggested_paths.product_page
    )
    issues = blog_issues + pdp_issues
    if not same_json(linked_data, build_jsonld(product, content.meta)):
        issues.append(Issue(
            code="json_ld", location="schema",
            detail="BlogPosting and Product must match grounded metadata and confirmed offer fields.",
        ))

    metadata = content.meta
    missing = missing_fields(product.product.facts)
    for location, value in {
        "blog": blog_text, "pdp": pdp_text,
        "blog_meta": f"{metadata.blog.title}\n{metadata.blog.description}",
        "pdp_meta": f"{metadata.pdp.title}\n{metadata.pdp.description}",
    }.items():
        for claim in scan_claims(value, product.unsupported_claims):
            issues.append(Issue(code="unsupported_claim", location=location, detail=claim))
        if polished:
            for phrase in scan_ai_phrases(value):
                issues.append(Issue(code="ai_phrase", location=location, detail=phrase))
        if location.startswith("pdp"):
            for field, pattern in (("price", PRICE), ("care", CARE)):
                if field in missing and pattern.search(_normalize(value)):
                    issues.append(Issue(code="missing_fact", location=location, detail=field))
    return QualityCheck(blog=blog, pdp=pdp, issues=issues)


def _clean(text: str) -> str:
    return " ".join(text.split())


def trace_texts(content: Content) -> dict[str, tuple[str, ...]]:
    return {
        "blog": (_clean(content.blog), _clean(visible_text(content.blog))),
        "pdp": (_clean(content.pdp), _clean(visible_text(content.pdp))),
        "blog_meta": (_clean(f"{content.meta.blog.title}\n{content.meta.blog.description}"),),
        "pdp_meta": (_clean(f"{content.meta.pdp.title}\n{content.meta.pdp.description}"),),
    }


def has_trace_quote(texts: dict[str, tuple[str, ...]], entry: TraceEntry | UnsupportedFinding) -> bool:
    quoted = r"(?<!\w)" + re.escape(_clean(entry.claim)) + r"(?!\w)"
    return any(re.search(quoted, text) for text in texts[entry.page])


def audit_issues(
    content: Content, audit: Audit, confirmed_facts: dict[str, JsonValue]
) -> list[Issue]:
    texts = trace_texts(content)
    issues = [
        Issue(code="ungrounded_claim", location=item.page, detail=f"{item.claim} — {item.reason}")
        for item in audit.unsupported
    ]
    claims: set[str] = set()
    paths: set[str] = set()
    for entry in audit.evidence:
        quote = _clean(entry.claim)
        if entry.json_path not in confirmed_facts or not same_json(
            entry.exact_value, confirmed_facts[entry.json_path]
        ):
            issues.append(Issue(code="fact_value", location=entry.page, detail=entry.json_path))
        elif not has_trace_quote(texts, entry):
            issues.append(Issue(code="fact_quote", location=entry.page, detail=entry.claim))
        elif entry.page in {"blog", "pdp"}:
            claims.add(quote.casefold())
            paths.add(entry.json_path)

    if len(claims) < 5 or len(paths) < 5:
        issues.append(Issue(
            code="fact_count", location="audit",
            detail=f"Found {len(claims)} distinct claims across {len(paths)} facts. Include at least five of each.",
        ))
    return issues
