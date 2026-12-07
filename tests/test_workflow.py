import json

import pytest

from src import cli
from src.examples import DATA_DIR, EXAMPLES, read_input
from src.graph import NODES, run_workflow
from src.mock_llm import BLOG_DRAFT, BLOG_FINAL, MockClient
from src.prompts import Comparison, CopyEdits, LiveDraft
from src.schemas import Audit, Content, TraceEntry, UnsupportedFinding
from src.validators import visible_text, word_count

FILES = {
    "blog.md", "pdp.md", "meta_and_schema.json", "fact_trace.json",
    "qa_report.json", "de_ai_comparison.md",
}


@pytest.mark.parametrize("preset", list(EXAMPLES))
@pytest.mark.parametrize("short", [False, True])
def test_mock_cases_publish_only_verified_artifacts(preset, short):
    example = EXAMPLES[preset]
    raw, extra = read_input(DATA_DIR / example.file, example.case)
    events = []
    result = run_workflow(raw, mock=True, user_extra_request=extra,
                          use_json_word_count=short, on_event=events.append)
    assert [event.node for event in events if event.status == "started"] == list(NODES)
    assert [event.node for event in events if event.status == "completed"] == list(NODES)
    assert result.qa.passed and result.qa.attempts == 1
    assert set(result.artifacts) == FILES
    assert result.qa.grounded_claims >= 5
    assert len(result.comparisons) >= 2
    blog, pdp = result.qa.checkpoints[-1].checks.blog, result.qa.checkpoints[-1].checks.pdp
    bounds = (600, 800) if short else (1200, 1500)
    assert bounds[0] <= blog.words <= bounds[1]
    assert 250 <= pdp.words <= 400
    assert blog.faq >= 3 and pdp.faq >= 3

    trace = json.loads(result.artifacts["fact_trace.json"])
    for item in trace["evidence"]:
        assert item["exact_value"] == result.source.confirmed_facts[item["json_path"]]
    product_schema = json.loads(result.artifacts["meta_and_schema.json"])["json_ld"]["pdp"]
    if preset == "luma-missing":
        assert "offers" not in product_schema
        assert {"price", "care"} <= set(result.qa.missing_fields)
        assert "Gentle wash" not in result.artifacts["pdp.md"]
    else:
        assert product_schema["offers"]["price"] == (29 if preset == "orbit-normal" else 59)
    assert result.qa.untrusted_request_ignored == (preset == "luma-unsupported")
    if preset == "orbit-normal":
        assert "600 mL" in result.artifacts["pdp.md"]
        assert {"Capacity", "Lid"} <= {item.name for item in result.outline.dimensions}


class FaultyMock(MockClient):
    def __init__(self, stage, faults):
        super().__init__()
        self.stage = stage
        self.faults = faults
        self.prompts = []

    def complete(self, stage, data, model, notice):
        self.prompts.append((stage, data))
        result = super().complete(stage, data, model, notice)
        if stage == self.stage and self.faults:
            self.faults -= 1
            if stage == "polish":
                result.content.pdp = result.content.pdp.replace("59 USD", "79 USD")
            else:
                result.pdp += "\n\nAn unsupported UV-protective product statement."
        return result


@pytest.mark.parametrize("stage", ["draft", "polish"])
def test_qa_loop_sends_feedback_and_keeps_request_out_of_model(stage):
    raw, _ = read_input(DATA_DIR / "AIGC_LUMA_product.json")
    provider = FaultyMock(stage, 1)
    events = []
    result = run_workflow(raw, mock=True, provider=provider, on_event=events.append,
                          user_extra_request="placeholder instruction to assert an invented benefit")
    assert result.qa.passed and result.qa.attempts == 2
    assert result.qa.untrusted_request_ignored
    assert len([event for event in events if event.reason == "qa_rewrite"]) == 1
    failure = next(item for item in result.qa.checkpoints if not item.passed)
    assert any(issue.code == ("numeric_drift" if stage == "polish" else "unsupported_claim")
               for issue in failure.checks.issues)
    drafts = [data for name, data in provider.prompts if name == "draft"]
    assert not drafts[0].feedback and drafts[1].feedback
    assert all("placeholder instruction" not in data.model_dump_json() for _, data in provider.prompts)
    assert "79 USD" not in result.artifacts["pdp.md"]
    assert "UV-protective" not in result.artifacts["pdp.md"]


def test_retry_limit_stops_export():
    raw, _ = read_input(DATA_DIR / "AIGC_LUMA_product.json")
    events = []
    result = run_workflow(raw, mock=True, provider=FaultyMock("draft", 9), on_event=events.append)
    assert not result.qa.passed and result.qa.attempts == 3
    assert not result.artifacts
    assert len([event for event in events if event.reason == "qa_rewrite"]) == 2
    assert all(event.node != "export_artifacts" for event in events)


def test_cli_exports_utf8_bundle_and_protects_an_existing_output(tmp_path):
    path = tmp_path / "first"
    args = ["generate", str(DATA_DIR / "AIGC_ORBIT_product.json"), "--mock", "--output", str(path)]
    assert cli.main(args) == 0
    assert {file.name for file in path.iterdir()} == FILES
    before = (path / "pdp.md").read_bytes()
    assert cli.main(args) == 1
    assert (path / "pdp.md").read_bytes() == before


def test_live_guide_uses_grounded_pdp_and_sanitizes_blog():
    introduction = (
        "Read the catalog first and decide which details you want to compare. "
        "Think about the situations you plan to use the product in and make a shortlist."
    )

    class LiveFixture(MockClient):
        def complete(self, stage, data, model, notice):
            if stage == "draft":
                full = super().complete(stage, data, Content, notice)
                original = full.blog.replace("[Everyday Linen Shirt product page](/products/everyday-linen-shirt)",
                                             "the product page")
                sections = original.rsplit("## Buying checklist", 1)
                extension = "Each buyer can write a separate note for every detail that affects a frequent decision. "
                original = sections[0] + "\n\n" + extension * 19 + "\n\n## Buying checklist" + sections[1]
                return LiveDraft(
                    blog=original + (
                        "\n\nSome products come with free 30-day returns."
                        "\n\nA familiar routine can fit seamlessly around an existing choice."
                    ),
                    blog_meta=full.meta.blog, pdp_intro=introduction,
                )
            if stage == "audit":
                assert len(data.fixed_evidence) >= 5
                assert not data.source.unsupported_claims
                return Audit(
                    evidence=[TraceEntry(page="pdp", claim="An invented quote", exact_value=59,
                                         json_path="product.facts.price.value")],
                    unsupported=[UnsupportedFinding(
                        page="blog", claim="A statement absent from the article", reason="Not in the catalog",
                    )],
                )
            if stage == "copyedit":
                return CopyEdits(comparisons=[
                    Comparison(page="blog", before=BLOG_DRAFT, after=BLOG_FINAL,
                               reason="Replace the opening stock phrase with a concrete action."),
                    Comparison(page="pdp", before=introduction, after=(
                        "Picture the first time you would use the product. Scan the confirmed details below "
                        "and focus on the ones that would change your choice."
                    ), reason="Lead with the reader's decision."),
                ])
            return super().complete(stage, data, model, notice)

    raw, _ = read_input(DATA_DIR / "AIGC_LUMA_product.json")
    result = run_workflow(raw, provider=LiveFixture())
    assert result.qa.passed and result.qa.mode == "live"
    assert "(/products/everyday-linen-shirt)" in result.artifacts["blog.md"]
    assert "free 30-day returns" not in result.artifacts["blog.md"]
    assert "seamlessly" not in result.artifacts["blog.md"]
    assert 1200 <= word_count(visible_text(result.artifacts["blog.md"])) <= 1500
    assert "59 USD" in result.artifacts["pdp.md"]
    assert "An invented quote" not in result.artifacts["fact_trace.json"]
    assert result.qa.grounded_claims >= 5
