"""Six LangGraph nodes shared by the CLI and Web console."""

import json
import re
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from time import perf_counter
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import JsonValue

from .catalog_copy import catalog_trace, render_product_page
from .llm_client import LanguageModel, OpenAIClient, Response
from .mock_llm import MockClient
from .prompts import (
    BlogAdditions,
    BlogExpansion,
    Comparison,
    CopyEdits,
    LiveDraft,
    Outline,
    Polished,
    PromptData,
    SourceContext,
    Stage,
)
from .schemas import (
    BLOG_WORDS,
    Audit,
    Content,
    Issue,
    Metadata,
    PageMeta,
    ProductInput,
    QualityCheck,
    Record,
    TraceEntry,
    build_jsonld,
    flatten_facts,
    missing_fields,
)
from .validators import (
    MARKDOWN,
    audit_issues,
    has_trace_quote,
    numeric_facts,
    quality_check,
    scan_ai_phrases,
    scan_claims,
    trace_texts,
    visible_text,
    word_count,
)

NODES = (
    "parse_and_guard", "plan_geo_outline", "generate_content",
    "fact_check_and_qa", "de_ai_polish", "export_artifacts",
)
MAX_REWRITES = 2


class NodeEvent(Record):
    status: Literal["started", "completed", "retry", "failed"]
    node: str
    attempt: int
    elapsed_ms: int | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    requests: int = 0
    qa_passed: bool | None = None
    reason: str | None = None
    detail: str | None = None
    retry_target: str | None = None


class Checkpoint(Record):
    attempt: int
    stage: Literal["draft", "polished"]
    passed: bool
    checks: QualityCheck


class QAReport(Record):
    passed: bool
    mode: Literal["mock", "live"]
    attempts: int
    missing_fields: list[str]
    untrusted_request_ignored: bool
    grounded_claims: int
    checkpoints: list[Checkpoint]


class RunResult(Record):
    qa: QAReport
    outline: Outline
    comparisons: list[Comparison]
    artifacts: dict[str, str]
    source: SourceContext


class WorkflowState(TypedDict, total=False):
    raw: JsonValue
    user_extra_request: str | None
    use_json_word_count: bool
    mode: Literal["mock", "live"]
    product: ProductInput
    source: SourceContext
    untrusted_request_ignored: bool
    outline: Outline
    draft: Content
    draft_audit: Audit | None
    final: Content
    final_audit: Audit | None
    comparisons: list[Comparison]
    artifacts: dict[str, str]
    checkpoints: list[Checkpoint]
    qa_passed: bool
    attempts: int


class RunCancelled(Exception):
    """The caller disconnected before the run finished."""


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def _report(state: WorkflowState) -> QAReport:
    audit = state.get("final_audit")
    claims = {
        " ".join(item.claim.casefold().split())
        for item in audit.evidence if item.page in {"blog", "pdp"}
    } if state["qa_passed"] and audit is not None else set()
    return QAReport(
        passed=state["qa_passed"], mode=state["mode"], attempts=state["attempts"],
        missing_fields=state["source"].missing_fields,
        untrusted_request_ignored=state["untrusted_request_ignored"],
        grounded_claims=len(claims), checkpoints=state["checkpoints"],
    )


def _polish_issues(draft: Content, polish: Polished) -> list[Issue]:
    def paragraph(text: str) -> str:
        return " ".join(text.split())

    final = polish.content
    before = {
        "blog": {paragraph(part) for part in draft.blog.split("\n\n")},
        "pdp": {paragraph(part) for part in draft.pdp.split("\n\n")},
    }
    after = {
        "blog": {paragraph(part) for part in final.blog.split("\n\n")},
        "pdp": {paragraph(part) for part in final.pdp.split("\n\n")},
    }
    good = {
        (item.page, paragraph(item.before))
        for item in polish.comparisons
        if paragraph(item.before) != paragraph(item.after)
        and paragraph(item.before) in before[item.page]
        and paragraph(item.after) in after[item.page]
    }
    issues = []
    if len(good) < 2 or len(good) != len(polish.comparisons):
        issues.append(Issue(
            code="comparison", location="polish",
            detail="Quote at least two distinct changed paragraphs from the before and after pages.",
        ))
    models = (
        ("blog", visible_text(draft.blog), visible_text(final.blog)),
        ("pdp", visible_text(draft.pdp), visible_text(final.pdp)),
        ("blog_meta", f"{draft.meta.blog.title}\n{draft.meta.blog.description}",
                      f"{final.meta.blog.title}\n{final.meta.blog.description}"),
        ("pdp_meta", f"{draft.meta.pdp.title}\n{draft.meta.pdp.description}",
                     f"{final.meta.pdp.title}\n{final.meta.pdp.description}"),
    )
    for page, initial, revised in models:
        if numeric_facts(initial) != numeric_facts(revised):
            issues.append(Issue(
                code="numeric_drift", location=page, detail="Preserve all numeric values during editing.",
            ))
    return issues


def _blog_headings(markdown: str) -> list[tuple[str, int, int, bool]]:
    tokens = MARKDOWN.parse(markdown)
    return [
        (tokens[index + 1].content, token.map[0], token.map[1],
         index + 3 < len(tokens) and tokens[index + 3].type == "paragraph_open")
        for index, token in enumerate(tokens) if token.type == "heading_open" and token.tag == "h2"
    ]


def _clean_buying_guide(markdown: str, source: SourceContext) -> str:
    blacklist = source.unsupported_claims
    product_names = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(name) for name in (source.name, source.brand)) + r")(?!\w)"
    )

    def blocked(copy: str) -> bool:
        text = visible_text(copy)
        return bool(product_names.search(text) or scan_claims(text, blacklist))

    lines = markdown.splitlines()
    tokens = MARKDOWN.parse(markdown)
    for index in range(len(tokens) - 1, 0, -1):
        token = tokens[index]
        if token.type != "inline" or token.map is None or not blocked(token.content):
            continue
        start, end = token.map
        if tokens[index - 1].type == "paragraph_open":
            raw = " ".join(lines[start:end])
            prefix = re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", raw)
            prose = raw[prefix.end():] if prefix else raw
            safe = [
                part for part in re.split(r"(?<=[.!?])\s+", prose)
                if not blocked(part)
            ]
            if safe:
                lines[start:end] = [(prefix[0] if prefix else "") + " ".join(safe)]
            elif prefix:
                lines[start:end] = []
            else:
                lines[start:end] = ["Check the catalog for details you need to compare before deciding."]
        elif tokens[index - 1].type == "heading_open":
            tag = tokens[index - 1].tag
            label = "What details should I confirm?" if tag == "h3" else "Details to confirm"
            lines[start:end] = ["#" * int(tag[1:]) + " " + label]
    return "\n".join(lines)


def _format_blog(markdown: str, product_path: str) -> str:
    lines = markdown.splitlines()
    headings = _blog_headings(markdown)
    lead = {
        "faq": "Start with these questions when you compare listings for the way you plan to use the item.",
        "checklist": "Use these checks to decide which details you need to confirm before you buy.",
    }
    checklist = False
    for index in range(len(headings) - 1, -1, -1):
        title, _, end, has_paragraph = headings[index]
        heading = title.casefold()
        if "checklist" in heading:
            checklist = True
            end_of_section = headings[index + 1][1] if index + 1 < len(headings) else len(lines)
            end_of_section = next(
                (line for line in range(end, end_of_section) if re.match(r"^#{1,6}\s+", lines[line])),
                end_of_section,
            )
            if not any(re.match(r"^\s*(?:[-*+]|\d+[.)])\s+", line) for line in lines[end:end_of_section]):
                lines[end_of_section:end_of_section] = [
                    "", "- Start with the setting you need the item for.",
                    "- Record the catalog details you can compare directly.",
                    "- Resolve unanswered questions before deciding.", "",
                ]
        if not has_paragraph:
            paragraph = next((text for key, text in lead.items() if key in heading), None)
            if paragraph:
                lines[end:end] = ["", paragraph, ""]
    if not checklist:
        lines.extend((
            "", "## Buying checklist", "", lead["checklist"], "",
            "- Start with the setting you need the item for.",
            "- Record the catalog details you can compare directly.",
            "- Resolve any unanswered questions before deciding.",
        ))
    if not any(
        child.type == "link_open" and child.attrGet("href") == product_path
        for token in MARKDOWN.parse("\n".join(lines)) for child in token.children or []
    ):
        lines.extend((
            "", "## Catalog example", "",
            (f"Apply the checklist to the [product detail page]({product_path}) "
            "by comparing its confirmed fields with the requirements you identified for your own routine."),
        ))
    return "\n".join(lines)


def _apply_blog_additions(
    blog: str, response: BlogAdditions, eligible: dict[str, int], upper: int, blacklist: list[str],
) -> str:
    line_additions: dict[int, list[str]] = {}
    used = word_count(visible_text(blog))
    seen = {" ".join(part.casefold().split()) for part in blog.split("\n\n")}
    for item in response.additions:
        paragraph = " ".join(item.paragraph.split())
        size = word_count(paragraph)
        if (
            item.heading not in eligible or paragraph.casefold() in seen or size < 15
            or used + size > upper or scan_claims(paragraph, blacklist)
        ):
            continue
        line_additions.setdefault(eligible[item.heading], []).append(paragraph)
        seen.add(paragraph.casefold())
        used += size
    lines = blog.splitlines()
    for index, paragraphs in sorted(line_additions.items(), reverse=True):
        lines[index:index] = ["", *("\n" + paragraph + "\n" for paragraph in paragraphs), ""]
    return "\n".join(lines)


def _trim_blog(markdown: str, lower: int, upper: int) -> str:
    words = word_count(visible_text(markdown))
    if words <= upper:
        return markdown

    tokens = MARKDOWN.parse(markdown)
    supporting = []
    eligible, direct_answer = False, False
    for index, token in enumerate(tokens):
        if token.type == "heading_open" and token.tag in {"h1", "h2", "h3"}:
            label = tokens[index + 1].content.casefold()
            eligible = token.tag == "h2" and not any(
                marker in label for marker in ("faq", "questions", "checklist", "example")
            )
            direct_answer = eligible
        elif eligible and token.type == "paragraph_open" and token.level == 0:
            if not direct_answer:
                start, end = token.map
                size = word_count(visible_text(tokens[index + 1].content))
                supporting.append((start, end, size))
            direct_answer = False
    remove = []
    # Work backwards so a section retains its opening answer and earliest explanation.
    for start, end, size in reversed(supporting):
        if words <= upper - min(15, (upper - lower) // 2):
            break
        if words - size >= lower:
            words -= size
            remove.append((start, end))
    lines = markdown.splitlines()
    for start, end in remove:
        del lines[start:end]
    return "\n".join(lines)


def _apply_copyedits(draft: Content, changes: CopyEdits) -> Polished:
    pages = {"blog": draft.blog.split("\n\n"), "pdp": draft.pdp.split("\n\n")}
    original = {page: parts.copy() for page, parts in pages.items()}
    applied = {}
    for item in changes.comparisons:
        document = pages[item.page]
        if item.before != item.after and document.count(item.before) == 1:
            index = document.index(item.before)
            document[index] = item.after
            applied[item.page, index] = item
    for page, parts in pages.items():
        for index, part in enumerate(parts):
            revised = re.sub(r"\bseamlessly\b(?:,\s*|\s+)?", "", part, flags=re.IGNORECASE)
            if revised != part and revised:
                prior = applied.get((page, index))
                reason = "Removed an unnecessary adverb."
                if prior is not None:
                    reason = f"{prior.reason} {reason}"
                parts[index] = revised
                applied[page, index] = Comparison(
                    page=page, before=original[page][index], after=revised, reason=reason,
                )
    content = draft.model_copy(update={page: "\n\n".join(parts) for page, parts in pages.items()})
    return Polished(
        content=content, comparisons=list(applied.values()) if len(applied) >= 2 else changes.comparisons,
    )


def run_workflow(
    raw: JsonValue,
    *,
    mock: bool = False,
    user_extra_request: str | None = None,
    use_json_word_count: bool = False,
    on_event: Callable[[NodeEvent], None] | None = None,
    cancelled: Callable[[], bool] | None = None,
    provider: LanguageModel | None = None,
) -> RunResult:
    """Run a fresh graph. Only a fully verified run returns publishable artifacts."""
    owned_client = OpenAIClient() if provider is None and not mock else None
    client = provider or owned_client or MockClient()

    def emit(status: Literal["started", "completed", "retry", "failed"], **info) -> None:
        if on_event:
            on_event(NodeEvent(status=status, **info))

    def ensure_active() -> None:
        if cancelled and cancelled():
            raise RunCancelled()

    def ask(
        stage: Stage, node: str, state: WorkflowState, response_model: type[Response],
        *, content: Content | None = None, attempt: int | None = None, feedback: list[str] | None = None,
        expansion: BlogExpansion | None = None,
        fixed_evidence: list[TraceEntry] | None = None,
    ) -> Response:
        def notice(reason: str, retry: int, detail: str) -> None:
            ensure_active()
            emit("retry", node=node, attempt=attempt or state["attempts"] or 1,
                 reason=reason, detail=f"{detail} (retry {retry})")

        ensure_active()
        source = state["source"]
        if not mock:
            # Keep the blacklist out of authoring context to avoid drawing those terms into the copy.
            source = source.model_copy(update={"unsupported_claims": []})
        response = client.complete(
            stage, PromptData(
                source=source, outline=state.get("outline"),
                content=content, feedback=feedback or [], expansion=expansion,
                fixed_evidence=fixed_evidence or [],
            ), response_model, notice,
        )
        ensure_active()
        return response

    def parse_and_guard(state: WorkflowState) -> WorkflowState:
        product = ProductInput.model_validate(state["raw"])
        missing = missing_fields(product.product.facts)
        permitted = {key: value for key, value in product.product.facts.items() if key not in missing}
        language = product.content_requests.blog
        source = SourceContext(
            name=product.product.name, brand=product.brand.name, category=product.product.category,
            scenarios=product.product.target_scenarios, audience=product.target_audience,
            blog_topic=language.topic, product_path=product.suggested_paths.product_page,
            blog_words=language.target_words if state["use_json_word_count"] else BLOG_WORDS,
            confirmed_facts=flatten_facts(permitted), missing_fields=missing,
            unsupported_claims=product.unsupported_claims,
        )
        return {
            "product": product, "source": source,
            "untrusted_request_ignored": bool((state.get("user_extra_request") or "").strip()),
            "user_extra_request": None,
        }

    def plan_geo_outline(state: WorkflowState) -> WorkflowState:
        return {"outline": ask("plan", "plan_geo_outline", state, Outline)}

    def generate_content(state: WorkflowState) -> WorkflowState:
        next_attempt = state["attempts"] + 1
        previous = state["checkpoints"]
        feedback = []
        if previous:
            for item in previous[-1].checks.issues:
                detail = item.detail
                if not mock and item.code in {"unsupported_claim", "ungrounded_claim", "missing_fact"}:
                    detail = "Remove discussion of every product attribute absent from the supplied catalog."
                line = f"{item.location}: {detail}"
                if line not in feedback:
                    feedback.append(line)
        if mock:
            draft = ask("draft", "generate_content", state, Content, attempt=next_attempt, feedback=feedback)
        else:
            source = state["source"]
            authored = ask("draft", "generate_content", state, LiveDraft, attempt=next_attempt, feedback=feedback)
            blacklist = source.unsupported_claims
            lower, upper = source.blog_words
            blog = _format_blog(_clean_buying_guide(authored.blog, source), source.product_path)
            blog = _trim_blog(blog, lower, upper)
            introduction = " ".join(visible_text(authored.pdp_intro).split())
            if scan_claims(introduction, blacklist) or not 23 <= word_count(introduction) <= 45:
                introduction = (
                    "Start with the catalog details and the way you expect to use the product. "
                    "Compare the attributes that matter for your routine before deciding which option to buy."
                )
            blog_meta = authored.blog_meta
            if scan_claims(f"{blog_meta.title}\n{blog_meta.description}", blacklist):
                blog_meta = PageMeta(title=source.blog_topic, description=(
                    "Compare practical buying criteria and use a checklist to review confirmed catalog details."
                ))
            draft = Content(
                blog=blog, pdp=render_product_page(source, introduction),
                meta=Metadata(blog=blog_meta, pdp=PageMeta(
                    title=f"{source.name} | {source.brand}",
                    description="Review confirmed catalog details, suggested uses and answers to buying questions.",
                )),
            )
            words = word_count(visible_text(blog))
            headings = _blog_headings(blog)
            headings_with_end = zip(headings, [entry[1] for entry in headings[1:]] + [len(blog.splitlines())])
            eligible = {
                heading: end for (heading, _, _, _), end in headings_with_end
                if not any(term in heading.casefold() for term in ("faq", "questions", "checklist", "example"))
            }
            if words < lower and eligible:
                extra = min(upper - words - 20, int((lower - words) * 1.25) + 100)
                passages = ask(
                    "expand_blog", "generate_content", state, BlogAdditions, content=draft,
                    attempt=next_attempt, expansion=BlogExpansion(
                        headings=list(eligible), additional_words=max(1, extra),
                    ),
                )
                blog = _apply_blog_additions(blog, passages, eligible, upper, blacklist)
            draft = draft.model_copy(update={"blog": blog.strip()})
        return {"draft": draft, "draft_audit": None, "final_audit": None, "attempts": next_attempt}

    def verify(
        state: WorkflowState, content: Content, node: str, polish: Polished | None = None
    ) -> tuple[Checkpoint, Audit | None]:
        data = build_jsonld(state["product"], content.meta)
        checks = quality_check(
            state["product"], content, data, state["source"].blog_words, polished=polish is not None
        )
        if polish is not None:
            checks.issues.extend(_polish_issues(state["draft"], polish))

        audit = None
        if checks.passed:
            facts = state["source"].confirmed_facts
            draft_audit = state["draft_audit"] if polish is not None else None
            texts = trace_texts(content)
            fixed = [
                item for item in catalog_trace(state["source"]) if has_trace_quote(texts, item)
            ] if not mock else []
            feedback = []
            for verification in range(1 if mock else 2):
                audit = ask("audit", node, state, Audit, content=content, feedback=feedback, fixed_evidence=fixed)
                if not mock:
                    # A verifier may propose text that the page never made. Only evaluate actual quotations.
                    audit.evidence = [item for item in audit.evidence if has_trace_quote(texts, item)]
                    audit.unsupported = [item for item in audit.unsupported if has_trace_quote(texts, item)]
                audit.evidence = [
                    *fixed,
                    *(item for item in audit.evidence if item not in fixed),
                ]
                if draft_audit is not None:
                    existing = {(item.page, item.claim, item.json_path) for item in audit.evidence}
                    audit.evidence.extend(
                        item for item in draft_audit.evidence if has_trace_quote(texts, item)
                        and (item.page, item.claim, item.json_path) not in existing
                    )
                issues = audit_issues(content, audit, facts)
                if not issues or any(item.code == "ungrounded_claim" for item in issues):
                    break
                if verification == 0 and not mock:
                    feedback = [
                        "Repair the previous evidence table using exact contiguous quotes and original JSON types.",
                        *(f"{item.location}: {item.detail}" for item in issues),
                    ]
                    emit("retry", node=node, attempt=state["attempts"], reason="audit_evidence",
                         detail="Verifying source paths and exact quotations again.")
            checks.issues.extend(issues)
            if draft_audit is not None:
                initial_paths = {item.json_path for item in draft_audit.evidence}
                final_paths = {item.json_path for item in audit.evidence}
                if not initial_paths <= final_paths:
                    checks.issues.append(Issue(
                        code="fact_drift", location="polish",
                        detail="The final fact trace must preserve the draft's confirmed paths.",
                    ))

        checkpoint = Checkpoint(
            attempt=state["attempts"], stage="polished" if polish is not None else "draft",
            passed=checks.passed, checks=checks,
        )
        return checkpoint, audit

    def fact_check_and_qa(state: WorkflowState) -> WorkflowState:
        check, audit = verify(state, state["draft"], "fact_check_and_qa")
        return {
            "qa_passed": check.passed, "draft_audit": audit,
            "checkpoints": [*state["checkpoints"], check],
        }

    def de_ai_polish(state: WorkflowState) -> WorkflowState:
        if mock:
            polish = ask("polish", "de_ai_polish", state, Polished, content=state["draft"])
        else:
            draft = state["draft"]
            priorities = [
                f"Replace this {page} paragraph and remove its stock phrasing: {part}"
                for page in ("blog", "pdp") for part in getattr(draft, page).split("\n\n")
                if scan_ai_phrases(visible_text(part))
            ]
            changes = ask("copyedit", "de_ai_polish", state, CopyEdits, content=draft, feedback=priorities)
            polish = _apply_copyedits(state["draft"], changes)
        check, audit = verify(state, polish.content, "de_ai_polish", polish)
        return {
            "final": polish.content, "comparisons": polish.comparisons, "final_audit": audit,
            "qa_passed": check.passed, "checkpoints": [*state["checkpoints"], check],
        }

    def export_artifacts(state: WorkflowState) -> WorkflowState:
        content = state["final"]
        report = _report(state)
        audit = state["final_audit"]
        assert audit is not None
        comparison = ["# Editorial comparison"]
        for item in state["comparisons"]:
            comparison.append(f"## {item.page.upper()}\n\n### Before\n\n{item.before}"
                              f"\n\n### After\n\n{item.after}\n\n### Reason\n\n{item.reason}")
        return {"artifacts": {
            "blog.md": content.blog + "\n",
            "pdp.md": content.pdp + "\n",
            "meta_and_schema.json": _json({
                "meta": content.meta.model_dump(mode="json"),
                "json_ld": build_jsonld(state["product"], content.meta),
            }),
            "fact_trace.json": _json(audit.model_dump(mode="json")),
            "qa_report.json": _json(report.model_dump(mode="json")),
            "de_ai_comparison.md": "\n\n".join(comparison) + "\n",
        }}

    def route(state: WorkflowState, source: str) -> Literal["pass", "retry", "stop"]:
        if state["qa_passed"]:
            return "pass"
        if state["attempts"] > MAX_REWRITES:
            return "stop"
        emit("retry", node=source, attempt=state["attempts"] + 1, reason="qa_rewrite",
             detail="Quality checks returned feedback for a rewrite. "
                    + " ".join(issue.detail for issue in state["checkpoints"][-1].checks.issues[:3]),
             retry_target="generate_content")
        return "retry"

    def observe(name: str, node: Callable[[WorkflowState], WorkflowState]):
        def observed(state: WorkflowState) -> WorkflowState:
            ensure_active()
            attempt = max(1, state["attempts"] + int(name == "generate_content"))
            previous = replace(client.usage)
            started = perf_counter()
            emit("started", node=name, attempt=attempt)
            try:
                update = node(state)
            except Exception:
                emit("failed", node=name, attempt=attempt, elapsed_ms=round((perf_counter() - started) * 1000))
                raise
            emit(
                "completed", node=name, attempt=attempt,
                elapsed_ms=round((perf_counter() - started) * 1000),
                input_tokens=client.usage.input_tokens - previous.input_tokens,
                output_tokens=client.usage.output_tokens - previous.output_tokens,
                requests=client.usage.requests - previous.requests,
                qa_passed=update.get("qa_passed"),
            )
            return update
        return observed

    graph = StateGraph(WorkflowState)
    for name, node in zip(NODES, (
        parse_and_guard, plan_geo_outline, generate_content, fact_check_and_qa, de_ai_polish, export_artifacts,
    )):
        graph.add_node(name, observe(name, node))
    graph.add_edge(START, NODES[0])
    for source, target in pairwise(NODES[:4]):
        graph.add_edge(source, target)
    graph.add_conditional_edges(
        "fact_check_and_qa", lambda state: route(state, "fact_check_and_qa"),
        {"pass": "de_ai_polish", "retry": "generate_content", "stop": END},
    )
    graph.add_conditional_edges(
        "de_ai_polish", lambda state: route(state, "de_ai_polish"),
        {"pass": "export_artifacts", "retry": "generate_content", "stop": END},
    )
    graph.add_edge("export_artifacts", END)
    try:
        state = graph.compile().invoke({
            "raw": raw, "mode": "mock" if mock else "live",
            "use_json_word_count": use_json_word_count,
            "user_extra_request": user_extra_request, "attempts": 0, "checkpoints": [],
        })
        return RunResult(
            qa=_report(state), outline=state["outline"], source=state["source"],
            comparisons=state.get("comparisons", []) if state["qa_passed"] else [],
            artifacts=state.get("artifacts", {}),
        )
    finally:
        if owned_client:
            owned_client.close()
