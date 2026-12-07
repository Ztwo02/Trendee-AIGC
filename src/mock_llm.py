"""Deterministic offline provider for exercising all six workflow nodes."""

import html
import json
import re
from collections import defaultdict

from pydantic import JsonValue

from .llm_client import Response, RetryNotice, Usage
from .prompts import (
    Comparison,
    Dimension,
    Outline,
    Polished,
    PromptData,
    SourceContext,
    Stage,
)
from .schemas import Audit, Content, Metadata, PageMeta, TraceEntry
from .validators import visible_text, word_count

FACT_ROOT = "product.facts"
FIRST_KEY = re.compile(r'\.([A-Za-z_]\w*)|\[("(?:\\.|[^"\\])*")\]')
BLOG_DRAFT = (
    "In today's fast-paced world, it can be tempting to delve into every feature at once. "
    "A more useful starting point is to picture an ordinary day and decide what you need the item to do."
)
BLOG_FINAL = (
    "Picture the first day you would use the item. Write down what it needs to do that day, "
    "then compare the details that affect that job. Leave nice-to-have features for the end."
)
PDP_DRAFT = (
    "Look no further for a starting point to evaluate your options. To decide whether this product "
    "fits your routine, review the catalog details and the suggested uses below."
)
PDP_FINAL = (
    "Start with the product details below. Compare them with the way you plan to use the item, "
    "then check anything the catalog leaves open before buying."
)

# Longer mock guides use a different additional discussion for each buying dimension.
DISCUSSION = (
    (
        ("Use an item you already know as a reference. Think about the moment it works well and the "
        "moment you stop wanting to use it. Describe both in plain language. Those observations "
        "are more useful than starting from a list of features you have never tried."),
        ("If the information on two options uses different terms, try rewriting the descriptions "
        "in the same vocabulary. Copy the actual specification into your notes first. Then add "
        "a separate sentence about what you think it means for you. Keeping those notes apart "
        "makes the comparison easier to revisit."),
        ("A question matters most when the answer would change your shortlist. If you can describe "
        "what you would do with either answer, the question belongs in your notes. If you would "
        "buy the same thing either way, set that question aside until the rest of the comparison is done."),
    ),
    (
        ("Use the setting where you have the least room to improvise. On a busy morning you might "
        "have fewer ways to compensate for a poor match than you do at home. Walk through the "
        "order of actions you take and look for any point where this buying criterion would affect a decision."),
        ("Compare the full description instead of a single word picked out of context. Terms that "
        "word the same feature differently can sound more decisive than they are. Leave yourself "
        "a short note on which catalog detail you relied on. That lets you repeat the comparison "
        "when a similar listing comes up later."),
        ("When a specification appears only in a picture, leave your interpretation provisional. "
        "Product illustrations can help you see how an item is presented. They do not answer every "
        "practical question. If a selected detail would make the item unsuitable for you, look "
        "for confirmation in the written description before you choose."),
    ),
    (
        ("Treat a recurring inconvenience differently from something that might happen once. "
        "A minor difference can matter when it affects the same part of every day. "
        "The reverse is also true. Think through the easier and the harder days before changing "
        "which option sits at the top of your list."),
        ("Decide how much room you have to adapt. You might be able to rearrange the things you "
        "already carry or use, but that is another decision with a cost in time and effort. Compare "
        "a choice against what you currently do before comparing it against a routine you have not tried yet."),
        ("If several options satisfy the same need, compare the information you can confirm for "
        "each one. A plain description with a directly relevant detail gives you something to check. "
        "A longer page is useful only when it resolves a question that would affect how you use the item."),
    ),
    (
        ("Give every option the same test in your notes. Ask the same question, record the answer "
        "in the same place, and distinguish a confirmed detail from a reasonable guess. If you "
        "cannot find an answer, keep that space open while you finish comparing the options that "
        "can already be assessed."),
        ("Think about a change of plans. A purchase for a regular routine sometimes ends up serving "
        "a different purpose once in a while. Decide whether that use is important enough to influence "
        "the purchase, and which of the confirmed details would make that extra use possible for you."),
        ("It is easier to resolve a precise question than a broad one. Write down the action you "
        "want to take, the detail you need to know, and the place you expect to find it. Ask for that "
        "detail if it stays unclear. Recheck your original requirement once you have the answer."),
    ),
    (
        ("Stop when you can explain your preferred option in a few ordinary sentences. State the "
        "situation you are buying for, the detail that mattered, and the practical reason the detail "
        "helps in that situation. If the explanation still depends on assumptions, you have identified "
        "what you need to verify before making the decision."),
        ("Leave time between making the shortlist and deciding when you can. Read your notes once "
        "without the descriptions open. A useful comparison should still make sense when the product "
        "names are out of view. Reopen the listing to confirm the details at the moment you are ready to act."),
        ("Save a simple record of the evidence that supported your decision. That may be a line "
        "from the catalog and a brief note on the routine you had in mind. It gives you a place to "
        "start if your priorities change or if you compare another option for the same use later."),
    ),
)


def _plain(text: str) -> str:
    return " ".join(text.split())


def _markdown(text: str) -> str:
    return re.sub(r"([\\*_#\[\]\x60])", r"\\\1", html.escape(_plain(text), quote=False))


def _groups(source: SourceContext) -> dict[str, list[tuple[str, JsonValue]]]:
    groups: dict[str, list[tuple[str, JsonValue]]] = defaultdict(list)
    for path, value in source.confirmed_facts.items():
        match = FIRST_KEY.match(path[len(FACT_ROOT):])
        if match is None:
            continue
        key = match[1] if match[1] is not None else json.loads(match[2])
        groups[key].append((path, value))
    return dict(groups)


def _label(key: str) -> str:
    return " ".join(key.replace("_", " ").replace("-", " ").split()).capitalize() or "Catalog detail"


def _plan(source: SourceContext) -> Outline:
    labels = dict.fromkeys(
        _label(key) for key in _groups(source) if key not in {"type", "price", "care"}
    )
    selected = list(labels)[:4]
    for label in ("Intended use", "Practical trade-offs", "Details to verify", "Buying priorities"):
        if label not in selected:
            selected.append(label)
        if len(selected) == 5:
            break
    budget = max(1, int(sum(source.blog_words) / 2 * 0.65 / len(selected)))
    return Outline(
        blog_intent="informational", pdp_intent="transactional",
        dimensions=[
            Dimension(
                name=label, target_words=budget,
                guidance=f"Compare {label.lower()} against the intended use and verify the catalog detail.",
            )
            for label in selected
        ],
    )


def _value(value: JsonValue) -> str:
    return _markdown(value) if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _fact_lines(source: SourceContext) -> list[tuple[str, list[tuple[str, JsonValue]]]]:
    lines = []
    for key, entries in _groups(source).items():
        if key == "price":
            amount_path, currency_path = f"{FACT_ROOT}.price.value", f"{FACT_ROOT}.price.currency"
            amount = source.confirmed_facts[amount_path]
            currency = source.confirmed_facts[currency_path]
            entries = [(amount_path, amount), (currency_path, currency)]
            phrase = f"{_value(amount)} {_value(currency)}"
        else:
            phrase = ", ".join(_value(value) for _, value in entries)
        line = f"{_markdown(_label(key))}: {phrase}"
        lines.append((line, entries))
    return lines[:9]


def _use(source: SourceContext, index: int) -> str:
    return _markdown(source.scenarios[index % len(source.scenarios)]) if source.scenarios else "everyday use"


def _blog(source: SourceContext, outline: Outline) -> str:
    sections = []
    actions = (
        "Identify the first detail that could rule out an option when you compare descriptions.",
        "Think about what the description helps you decide before looking at additional features.",
        "Record how this detail would affect a frequent decision in that setting.",
        "Check the wording and note what you would still need to confirm yourself.",
        "Give your regular routine more weight than an occasional use unless that occasional use is essential.",
    )
    for index, dimension in enumerate(outline.dimensions):
        sections.append([
            f"## {_markdown(dimension.name)}",
            (f"Compare {_markdown(dimension.name.lower())} against what you need for {_use(source, index)}. "
            f"{actions[index]} A detail earns a place on your shortlist when it helps you choose "
            "between options for a real situation."),
            ("Write the requirement as a simple test you could apply to any listing. "
            "Use the same language for each candidate so differences in the descriptions "
            "do not get mistaken for differences in the items themselves."),
        ])

    tail = (
        "## Buying checklist\n\n"
        "Use this list to narrow the choices before you start comparing the listings in detail.\n\n"
        "- Write down the setting you are buying for and what happens there on an ordinary day.\n"
        "- Decide which detail could make an option unsuitable regardless of its other features.\n"
        "- Copy the catalog wording for every detail that affects the decision.\n"
        "- Keep unresolved questions next to the matched details so you can check them in one pass.\n\n"
        "## Product example\n\n"
        f"The [{_markdown(source.name)} product page]({source.product_path}) shows how a single listing "
        "presents its confirmed details. Apply the same checklist to it and to any other product "
        "you are considering. A stated use gives you somewhere to begin the comparison.\n\n"
        "## FAQ\n\n"
        "Use these answers when your shortlist contains similar options or you have gaps in your notes.\n\n"
        "### What should I check first?\n\n"
        f"Start with the routine you expect to repeat, such as {_use(source, 0)}. Look for the detail "
        "that would affect that routine every time. It will often help you narrow the field sooner "
        "than working through every listed attribute in order.\n\n"
        "### How should I compare two similar listings?\n\n"
        "Read the description for each one using the same questions. Put the wording side by side, "
        "then read it in the context of your own use. Mark any blank answer for follow-up only if "
        "it could change the decision.\n\n"
        "### What if a detail I need is missing?\n\n"
        "Keep the question open and seek confirmation. If the detail matters to how you would use "
        "the item, wait for a clear answer or consider an option whose relevant details are already documented."
    )
    start = f"# {_markdown(source.blog_topic)}\n\n{BLOG_DRAFT}\n\n"

    def render() -> str:
        return start + "\n\n".join("\n\n".join(section) for section in sections) + "\n\n" + tail

    low, high = source.blog_words
    target = low + min(70, (high - low) // 2)
    for row in zip(*DISCUSSION):
        for section, passage in zip(sections, row):
            words = word_count(visible_text(render()))
            if words >= target:
                return render()
            if words + word_count(passage) + 5 <= high:
                section.append(passage)
    return render()


def _draft(data: PromptData) -> Content:
    source = data.source
    assert data.outline is not None
    name = _markdown(source.name)
    scenario = _use(source, 0)
    alternatives = ", ".join(_markdown(item) for item in source.scenarios) or "your intended routine"
    evidence = "\n".join(f"- {line}" for line, _ in _fact_lines(source))
    pdp = (
        f"# {name}\n\n{PDP_DRAFT}\n\n"
        "## Confirmed product details\n\n"
        f"{name} is listed by {_markdown(source.brand)}. Use the details below to check how the "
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
    return Content(
        blog=_blog(source, data.outline), pdp=pdp,
        meta=Metadata(
            blog=PageMeta(
                title=source.blog_topic,
                description="Compare practical buying criteria and use a checklist to review the details.",
            ),
            pdp=PageMeta(
                title=f"{source.name} | {source.brand}",
                description="See confirmed product details, suggested uses and answers to buying questions.",
            ),
        ),
    )


def _audit(data: PromptData) -> Audit:
    assert data.content is not None
    evidence = [
        TraceEntry(page="pdp", claim=line, json_path=path, exact_value=value)
        for line, entries in _fact_lines(data.source)
        if line in data.content.pdp
        for path, value in entries
    ]
    return Audit(evidence=evidence, unsupported=[])


def _polish(data: PromptData) -> Polished:
    assert data.content is not None
    return Polished(
        content=data.content.model_copy(update={
            "blog": data.content.blog.replace(BLOG_DRAFT, BLOG_FINAL, 1),
            "pdp": data.content.pdp.replace(PDP_DRAFT, PDP_FINAL, 1),
        }),
        comparisons=[
            Comparison(page="blog", before=BLOG_DRAFT, after=BLOG_FINAL,
                       reason="Replaces a stock opening with a specific first-day comparison."),
            Comparison(page="pdp", before=PDP_DRAFT, after=PDP_FINAL,
                       reason="Removes the sales cliché and directs the reader to the catalog facts."),
        ],
    )


class MockClient:
    def __init__(self):
        self.usage = Usage()

    def complete(
        self, stage: Stage, data: PromptData, model: type[Response], notice: RetryNotice
    ) -> Response:
        result = {
            "plan": lambda: _plan(data.source),
            "draft": lambda: _draft(data),
            "audit": lambda: _audit(data),
            "polish": lambda: _polish(data),
        }[stage]()
        return model.model_validate(result.model_dump())
