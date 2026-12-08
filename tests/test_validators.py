import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.schemas import (
    Audit,
    Content,
    Metadata,
    ProductInput,
    TraceEntry,
    build_jsonld,
    flatten_facts,
    missing_fields,
)
from src.validators import (
    audit_issues,
    quality_check,
    scan_ai_phrases,
    scan_claims,
    visible_text,
    word_count,
)

DATA = Path(__file__).resolve().parents[1] / "data"


@pytest.fixture
def product():
    return ProductInput.model_validate_json((DATA / "AIGC_LUMA_product.json").read_bytes())


@pytest.fixture
def meta():
    return Metadata.model_validate({
        "blog": {"title": "A buying guide", "description": "Compare by intended use."},
        "pdp": {"title": "Everyday Linen Shirt", "description": "View confirmed details."},
    })


def test_official_input_shapes(product):
    orbit = ProductInput.model_validate_json((DATA / "AIGC_ORBIT_product.json").read_bytes())
    assert product.content_requests.blog.target_words == (600, 800)
    assert orbit.product.facts["capacity"] == "600 mL"
    assert product.product.facts["fit"] == "relaxed fit"


def test_dynamic_paths_keep_types_indices_and_distinct_keys():
    assert flatten_facts({
        "flags": [False, None, "", {"value": 7}],
        "a.b": "flat",
        "a": {"b": "nested"},
        "zero": 0,
        "empty": {"blank": [], "nothing": None},
    }) == {
        "product.facts.flags[0]": False,
        "product.facts.flags[3].value": 7,
        'product.facts["a.b"]': "flat",
        "product.facts.a.b": "nested",
        "product.facts.zero": 0,
    }


def test_offers_are_grounded_and_missing_price_is_omitted(product, meta):
    linked = build_jsonld(product, meta)
    assert linked["blog"]["@type"] == "BlogPosting"
    assert linked["pdp"]["@context"] == "https://schema.org"
    assert linked["pdp"]["offers"] == {"@type": "Offer", "price": 59, "priceCurrency": "USD"}
    del product.product.facts["price"]
    del product.product.facts["care"]
    linked = json.loads(json.dumps(build_jsonld(product, meta)))
    assert "offers" not in linked["pdp"]
    assert {"price", "care", "shipping", "warranty", "ratings"} <= set(
        missing_fields(product.product.facts)
    )


@pytest.mark.parametrize("price", [{}, {"value": 59}, {"value": True, "currency": "USD"},
                                   {"value": -1, "currency": "USD"}, {"value": 5, "currency": "usd"}])
def test_invalid_offer_degrades(product, meta, price):
    product.product.facts["price"] = price
    assert "offers" not in build_jsonld(product, meta)["pdp"]
    assert "price" in missing_fields(product.product.facts)


def test_input_rejects_reverse_range_and_nonlocal_path(product):
    product.content_requests.blog.target_words = (800, 600)
    product.suggested_paths.product_page = r"/\elsewhere.example"
    with pytest.raises(ValidationError) as failure:
        ProductInput.model_validate(product.model_dump())
    assert len(failure.value.errors()) == 2


@pytest.mark.parametrize(("claim", "text"), [
    ("wrinkle-free", "WRINKLE‑FREE"),
    ("UV protection", "UV-protective"),
    ("UV protection", "blocks harmful UV"),
    ("free returns", "free 30-day returns"),
    ("stock availability", "Available now"),
    ("ratings/reviews", "A 4.8-star rating"),
    ("verified reviews", "44 customer reviews"),
    ("exact dimensions", "35 cm long"),
    ("exact dimensions", "Measures 8″ across"),
    ("certified sustainable", "a sustainability certification"),
    ("lifetime warranty", "limited lifetime guarantee"),
    ("dishwasher safe", "safe in the dishwasher"),
    ("dishwasher safe", "Dishwasher use may compromise the lid seal."),
    ("leakproof", "leak-proof"),
    ("leakproof", "dependable leak resistance"),
    ("keeps drinks cold for 24 hours", "stays cold for 24h"),
    ("BPA-free certification", "free of BPA"),
])
def test_blacklist_lexical_and_concept_variants(claim, text):
    assert scan_claims(text, [claim]) == [claim]
    assert scan_claims(text, []) == []


def test_boundaries_and_ai_phrases():
    assert scan_claims("This holds 600 mL.", ["exact dimensions"]) == []
    assert scan_claims("An ultraviolet display", ["UV protection"]) == []
    assert scan_ai_phrases("In today’s fast‑paced world, elevate your routine.") == [
        "elevate", "in today's fast paced world"
    ]
    assert word_count(visible_text("Read [the product page](/some-long-path).")) == 4


def example_content(meta):
    faq = (
        "## FAQ\n\nHere are practical answers.\n\n"
        "### Is there a choice?\n\nCheck the notes.\n\n"
        "### How can I compare?\n\nUse the list.\n\n"
        "### What should I check?\n\nPick a use case.\n"
    )
    return Content(
        blog=(
            "# Guide\n\n## First choice\n\nCompare what matters in your own routine.\n\n"
            "## Second choice\n\nThink about use.\n\n"
            "## Buying checklist\n\nCompare with these steps.\n\n- Set your priorities.\n"
            "- Check the [product page](/products/everyday-linen-shirt).\n\n" + faq
        ),
        pdp="# Product\n\n" + "Choose from the catalog. " * 62 + "\n\n" + faq,
        meta=meta,
    )


def test_word_ranges_faq_structure_and_link(product, meta):
    content = example_content(meta)
    linked = build_jsonld(product, meta)
    checked = quality_check(product, content, linked, (50, 100))
    assert checked.passed, checked.issues
    assert checked.pdp.faq == 3
    checked = quality_check(product, content, linked, (1200, 1500))
    assert [(item.location, item.code) for item in checked.issues] == [("blog", "word_count")]
    content.blog = content.blog.replace("### Is there a choice?", "### How can I compare?")
    content.blog = content.blog.replace("/products/everyday-linen-shirt", "/products/wrong")
    assert {item.code for item in quality_check(product, content, linked, (50, 100)).issues} == {
        "faq", "internal_link"
    }


def test_pdp_rejects_unsupported_claims_missing_facts_and_null_offer(product, meta):
    content = example_content(meta)
    del product.product.facts["price"]
    del product.product.facts["care"]
    content.pdp += "\nCosts $55. Machine wash and air dry. UV-**protective**."
    linked = build_jsonld(product, meta)
    linked["pdp"]["offers"] = None
    result = quality_check(product, content, linked, (50, 100))
    assert ("unsupported_claim", "UV protection") in [(i.code, i.detail) for i in result.issues]
    assert {item.detail for item in result.issues if item.code == "missing_fact"} == {"price", "care"}
    assert any(item.code == "json_ld" for item in result.issues)


def test_trace_requires_visible_distinct_claims_and_exact_values(meta):
    data = {"product.facts.number": 1, "product.facts.bool": False}
    content = Content(
        blog="# Guide",
        pdp="# Proof\n\nThe numeral appears.",
        meta=meta,
    )
    evidence = [
        TraceEntry(page="pdp", claim="The numeral appears.", json_path="product.facts.number", exact_value=1),
        TraceEntry(page="pdp", claim="Fabricated text", json_path="product.facts.bool", exact_value=False),
        TraceEntry(page="pdp", claim="The numeral appears.", json_path="product.facts.number", exact_value=True),
    ]
    issues = audit_issues(content, Audit(evidence=evidence, unsupported=[]), data)
    assert [issue.code for issue in issues] == ["fact_quote", "fact_value", "fact_count"]
