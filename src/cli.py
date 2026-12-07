"""Command-line entry points for generating GEO artifacts and serving the console."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from pydantic import ValidationError

from .examples import ROOT, read_input
from .graph import NodeEvent, run_workflow
from .llm_client import LLMError


def write_artifacts(output: Path, artifacts: dict[str, str]) -> None:
    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".trendee-") as temporary:
        bundle = Path(temporary) / "bundle"
        bundle.mkdir()
        for name, value in artifacts.items():
            (bundle / name).write_text(value, encoding="utf-8", newline="\n")
        bundle.rename(output)


def _progress(event: NodeEvent) -> None:
    if event.status == "completed":
        tokens = event.input_tokens + event.output_tokens
        print(f"{event.node}  {event.elapsed_ms} ms  {tokens} tokens", file=sys.stderr)
    elif event.status == "retry":
        print(f"{event.node} retry • {event.detail}", file=sys.stderr)


def generate(args: argparse.Namespace) -> int:
    raw, scenario_request = read_input(args.input, args.scenario)
    output = args.output or ROOT / "deliverables" / f"local-{uuid4().hex[:12]}"
    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")
    result = run_workflow(
        raw,
        mock=args.mock,
        use_json_word_count=args.use_json_word_count,
        user_extra_request=args.user_extra_request if args.user_extra_request is not None else scenario_request,
        on_event=_progress,
    )
    if not result.qa.passed:
        print(f"QA failed after {result.qa.attempts} attempt(s).", file=sys.stderr)
        for issue in result.qa.checkpoints[-1].checks.issues:
            print(f"  {issue.location} / {issue.code}: {issue.detail}", file=sys.stderr)
        return 2
    write_artifacts(output, result.artifacts)
    print(output.resolve())
    return 0


def serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("src.web_app:app", host=args.host, port=args.port)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate grounded English GEO content.")
    subcommands = parser.add_subparsers(required=True)

    generation = subcommands.add_parser("generate", help="Generate and validate a Blog and PDP.")
    generation.add_argument("input", type=Path, help="Path to a product JSON file.")
    generation.add_argument("--output", type=Path, help="New output directory.")
    generation.add_argument("--mock", action="store_true", help="Use the offline provider.")
    generation.add_argument("--use-json-word-count", action="store_true", help="Use Blog bounds from the input.")
    generation.add_argument("--scenario", choices=("normal", "unsupported_claim", "missing_data"), default="normal")
    generation.add_argument("--user-extra-request", help="Optional untrusted request for the guard to isolate.")
    generation.set_defaults(run=generate)

    server = subcommands.add_parser("serve", help="Serve the FastAPI Web console.")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", type=int, default=8000)
    server.set_defaults(run=serve)

    args = parser.parse_args(argv)
    try:
        return args.run(args)
    except ValidationError as error:
        for issue in error.errors(include_input=False, include_url=False, include_context=False):
            print(f"{'.'.join(map(str, issue['loc']))}: {issue['msg']}", file=sys.stderr)
        return 1
    except (OSError, ValueError, LLMError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
