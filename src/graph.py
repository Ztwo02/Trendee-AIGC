"""Six LangGraph nodes shared by the CLI and Web console."""

import json
from collections.abc import Callable
from dataclasses import replace
from itertools import pairwise
from time import perf_counter
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import JsonValue

from .llm_client import LanguageModel, OpenAIClient, Response
from .mock_llm import MockClient
from .prompts import Comparison, Outline, Polished, PromptData, SourceContext, Stage
from .schemas import (
    BLOG_WORDS,
    Audit,
    Content,
    Issue,
    ProductInput,
    QualityCheck,
    Record,
    build_jsonld,
    flatten_facts,
    missing_fields,
)
from .validators import audit_issues, numeric_facts, quality_check, visible_text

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
    ) -> Response:
        def notice(reason: str, retry: int, detail: str) -> None:
            ensure_active()
            emit("retry", node=node, attempt=attempt or state["attempts"] or 1,
                 reason=reason, detail=f"{detail} (retry {retry})")

        ensure_active()
        response = client.complete(
            stage, PromptData(
                source=state["source"], outline=state.get("outline"),
                content=content, feedback=feedback or [],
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
        feedback = [
            f"{item.location}: {item.detail}" for item in previous[-1].checks.issues
        ] if previous else []
        draft = ask("draft", "generate_content", state, Content, attempt=next_attempt, feedback=feedback)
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
            audit = ask("audit", node, state, Audit, content=content)
            checks.issues.extend(audit_issues(content, audit, state["source"].confirmed_facts))
            if polish is not None and state["draft_audit"] is not None:
                initial_paths = {item.json_path for item in state["draft_audit"].evidence}
                final_paths = {item.json_path for item in audit.evidence}
                if initial_paths != final_paths:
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
        polish = ask("polish", "de_ai_polish", state, Polished, content=state["draft"])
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
             detail="Quality checks returned feedback for a rewrite.", retry_target="generate_content")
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
