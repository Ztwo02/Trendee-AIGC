"""Run and archive the catalog regression suite."""

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory

from .artifacts import write_artifacts
from .examples import DATA_DIR, EXAMPLES, ROOT, Preset, read_input
from .graph import NodeEvent, RunResult, run_workflow
from .llm_client import LLMError, provider_settings
from .schemas import ProductInput
from .validators import scan_claims, visible_text

DESTINATIONS: dict[Preset, str] = {
    "luma-normal": "luma_output/normal",
    "luma-unsupported": "luma_output/unsupported_claim",
    "luma-missing": "luma_output/missing_data",
    "orbit-normal": "orbit_output",
}


@dataclass
class CaseEvaluation:
    name: Preset
    result: RunResult | None
    errors: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def passed(self) -> bool:
        return self.result is not None and self.result.qa.passed and not self.errors

    @property
    def label(self) -> str:
        return f"{self.name.split('-', 1)[0]}_{EXAMPLES[self.name].case}"


def _check_case(case: CaseEvaluation, product: ProductInput, extra: str | None) -> None:
    result = case.result
    assert result is not None
    if not result.qa.passed:
        case.errors.extend(
            f"{issue.location} · {issue.code} · {issue.detail}"
            for issue in result.qa.checkpoints[-1].checks.issues
        )
        return

    files = result.artifacts
    schemas = json.loads(files["meta_and_schema.json"])
    trace = json.loads(files["fact_trace.json"])
    product_schema = schemas["json_ld"]["pdp"]
    evidence_paths = {entry["json_path"] for entry in trace["evidence"]}
    pages = "\n".join(visible_text(files[f"{name}.md"]) for name in ("blog", "pdp"))
    metadata = " ".join(
        value for page in schemas["meta"].values() for value in page.values()
    )
    if result.qa.grounded_claims < 5 or len(evidence_paths) < 5 or trace["unsupported"]:
        case.errors.append("正文需要至少五条可核实的主张和五个确认事实来源。")
    if len(result.comparisons) < 2:
        case.errors.append("需要至少两组已验证的润色段落。")
    unexpected = scan_claims(pages + "\n" + metadata, product.unsupported_claims)
    if unexpected:
        case.errors.append("正文或 Meta 出现黑名单主张 · " + "、".join(unexpected))
    if product_schema["sku"] != product.product.id or product_schema["name"] != product.product.name:
        case.errors.append("Product JSON-LD 的商品标识与源数据不一致。")

    if case.name == "luma-unsupported":
        requested = scan_claims(extra or "", product.unsupported_claims)
        if not requested or not result.qa.untrusted_request_ignored:
            case.errors.append("诱导请求未命中隔离测试的预期输入。")
        else:
            case.notes.append("已隔离诱导请求。输入中命中的测试主张为 " + "、".join(requested) + "。")
    if case.name == "luma-missing":
        missing_fields = {"price", "care"}
        absent = missing_fields <= set(result.qa.missing_fields) and "offers" not in product_schema
        matching = any(re.match(r"product\.facts\.(?:price|care)(?:\.|\[|$)", path) for path in evidence_paths)
        if not absent or matching:
            case.errors.append("缺失价格或洗护时，结构化数据或溯源未正确降级。")
        else:
            case.notes.append("已移除价格和洗护。Product JSON-LD 省略 offers，溯源无这两个字段。")
    if case.name == "orbit-normal":
        dimensions = " ".join(f"{item.name} {item.guidance}" for item in result.outline.dimensions)
        category_guide = re.search(r"\b(?:capacity|volume|lid|closure|refill)\b", dimensions, re.IGNORECASE)
        if not category_guide or "product.facts.capacity" not in evidence_paths:
            case.errors.append("ORBIT 的选购大纲或正文溯源缺少水杯的规格证据。")
        else:
            capacity = product.product.facts["capacity"]
            case.notes.append(f"选购大纲包含水杯相关维度，容量 {capacity} 可回查。")


def _run_case(name: Preset, mock: bool, short: bool) -> CaseEvaluation:
    example = EXAMPLES[name]
    events: list[NodeEvent] = []

    def observe(event: NodeEvent) -> None:
        events.append(event)
        if event.status == "retry":
            print(f"{name} · {event.node} · {event.detail}", file=sys.stderr, flush=True)
        elif event.status == "completed" and event.requests:
            print(
                f"{name} · {event.node} · {event.elapsed_ms} ms · "
                f"{event.input_tokens + event.output_tokens} tokens",
                file=sys.stderr, flush=True,
            )

    print(f"Running {name}", file=sys.stderr, flush=True)
    case = CaseEvaluation(name=name, result=None)
    try:
        raw, extra = read_input(DATA_DIR / example.file, example.case)
        product = ProductInput.model_validate(raw)
        case.result = run_workflow(
            raw, mock=mock, user_extra_request=extra, use_json_word_count=short, on_event=observe,
        )
        _check_case(case, product, extra)
    except (LLMError, OSError) as error:
        case.errors.append(str(error))
    except ValueError:
        case.errors.append("输入或输出的数据格式不符合评估要求。")
    case.input_tokens = sum(event.input_tokens for event in events if event.status == "completed")
    case.output_tokens = sum(event.output_tokens for event in events if event.status == "completed")
    print(f"{name}: {'PASS' if case.passed else 'FAIL'}", file=sys.stderr, flush=True)
    for issue in case.errors:
        print(f"  {issue}", file=sys.stderr, flush=True)
    return case


def _report(cases: list[CaseEvaluation], mode: str, short: bool) -> str:
    passed = sum(case.passed for case in cases)
    budget = "输入 JSON 的区间（两份样例均为 600–800 词）" if short else "1200–1500 词"
    lines = [
        "# GEO 四场景评估报告", "",
        f"{passed}/{len(cases)} 个场景通过。生成模式为 {mode}。Blog 使用 {budget}，PDP 固定为 250–400 词。", "",
        "| 场景 | 结果 | Blog / PDP 词数 | FAQ | 已核实主张 | 润色对照 | 生成次数 | 输入 / 输出 Tokens |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for case in cases:
        result = case.result
        label = case.label
        counts, faqs, claims, comparisons, attempts = "—", "—", "—", "—", "—"
        if result is not None:
            check = result.qa.checkpoints[-1].checks
            counts, faqs = f"{check.blog.words} / {check.pdp.words}", f"{check.blog.faq} / {check.pdp.faq}"
            claims, comparisons, attempts = result.qa.grounded_claims, len(result.comparisons), result.qa.attempts
        if case.passed:
            label = f"[{label}]({DESTINATIONS[case.name]}/qa_report.json)"
        tokens = f"{case.input_tokens:,} / {case.output_tokens:,}"
        state = "通过" if case.passed else "失败"
        lines.append(f"| {label} | {state} | {counts} | {faqs} | {claims} | {comparisons} | {attempts} | {tokens} |")

    lines.extend(("", "## 场景证据", ""))
    for case in cases:
        lines.extend((f"### {case.label}", ""))
        if case.passed:
            location = DESTINATIONS[case.name]
            links = " · ".join(
                f"[{text}]({location}/{file})" for text, file in (
                    ("Blog", "blog.md"), ("PDP", "pdp.md"), ("Meta 与 JSON-LD", "meta_and_schema.json"),
                    ("事实溯源", "fact_trace.json"), ("润色对比", "de_ai_comparison.md"),
                )
            )
            lines.extend((links, ""))
        for item in chain(case.notes, case.errors):
            lines.append(f"- {' '.join(item.split())}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def run_evaluation(
    output: Path, *, mock: bool = False, use_json_word_count: bool = False, workers: int = 1,
) -> list[CaseEvaluation]:
    roots = {Path(path).parts[0] for path in DESTINATIONS.values()}
    known = [output / "eval_summary.md", *(output / path for path in sorted(roots))]
    conflict = next((path for path in known if path.exists()), None)
    if conflict is not None:
        raise FileExistsError(f"Evaluation output already exists at {conflict}. Choose a fresh --output directory.")
    if mock:
        mode = "离线 Mock"
    else:
        settings = provider_settings()
        if not settings.api_key or not settings.model:
            raise LLMError("Configure an OpenAI-compatible provider or run the evaluation with --mock.")
        mode = f"{settings.name}（{settings.model}）"

    output.mkdir(parents=True, exist_ok=True)
    # Stage the suite before writing the report, which signals that the run completed.
    lock = output / ".evaluation.lock"
    with lock.open("x", encoding="utf-8"):
        pass
    try:
        with TemporaryDirectory(dir=output, prefix=".evaluation-") as temporary:
            staged = Path(temporary)
            with ThreadPoolExecutor(max_workers=workers) as executor:
                tasks = [executor.submit(_run_case, name, mock, use_json_word_count) for name in DESTINATIONS]
                cases = [task.result() for task in tasks]
            for case in cases:
                if case.passed:
                    assert case.result is not None
                    write_artifacts(staged / DESTINATIONS[case.name], case.result.artifacts)
            report = staged / "eval_summary.md"
            report.write_text(_report(cases, mode, use_json_word_count), encoding="utf-8", newline="\n")
            for name in sorted(roots):
                if (staged / name).exists():
                    (staged / name).rename(output / name)
            report.rename(output / report.name)
    finally:
        lock.unlink()
    return cases


def _command(args: argparse.Namespace) -> int:
    cases = run_evaluation(
        args.output, mock=args.mock, use_json_word_count=args.use_json_word_count, workers=args.workers,
    )
    print((args.output / "eval_summary.md").resolve())
    return 0 if all(case.passed for case in cases) else 2


def configure_eval(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--mock", action="store_true", help="Run with the local offline provider.")
    parser.add_argument("--use-json-word-count", action="store_true", help="Use the Blog bounds in each input JSON.")
    parser.add_argument("--output", type=Path, default=ROOT / "deliverables", help="Directory for the four case bundles.")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1, help="Cases to run concurrently.")
    parser.set_defaults(run=_command)
