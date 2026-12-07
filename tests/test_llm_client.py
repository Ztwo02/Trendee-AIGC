import json

import httpx
import openai
import pytest

from src import llm_client
from src.prompts import PromptData, SourceContext
from src.schemas import PageMeta


@pytest.fixture
def context():
    return PromptData(source=SourceContext(
        name="Sample", brand="Brand", category="catalog/example", scenarios=[],
        audience="Shoppers", blog_topic="A guide", product_path="/sample",
        blog_words=(1200, 1500), confirmed_facts={}, missing_fields=[], unsupported_claims=[],
    ))


def setup_client(monkeypatch, transport):
    factory = openai.OpenAI
    monkeypatch.setenv("OPENAI_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-token")
    monkeypatch.setenv("MODEL_NAME", "test-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://provider.example/v1")
    monkeypatch.setenv("OPENAI_JSON_MODE", "true")
    monkeypatch.setattr(llm_client.openai, "OpenAI", lambda **kwargs: factory(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(transport))
    ))
    return llm_client.OpenAIClient()


def response(text):
    return httpx.Response(200, json={
        "id": "completion", "model": "test-model", "object": "chat.completion", "created": 0,
        "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": text}}],
        "usage": {"prompt_tokens": 25, "completion_tokens": 9, "total_tokens": 34},
    })


def test_retries_rate_limit_and_repairs_structured_response(monkeypatch, context):
    requests = []
    notices = []
    sleeps = []

    def transport(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            return httpx.Response(429, json={"error": {"message": "Too many calls"}},
                                  headers={"Retry-After": "0.1"})
        if len(requests) == 2:
            return response('{"title":"Title"}')
        return response('{"title":"Title","description":"Description"}')

    client = setup_client(monkeypatch, transport)
    monkeypatch.setattr(llm_client.time, "sleep", sleeps.append)
    try:
        value = client.complete("draft", context, PageMeta, lambda *fields: notices.append(fields))
    finally:
        client.close()
    assert value.description == "Description"
    assert [item[0] for item in notices] == ["provider_backoff", "structured_output"]
    assert sleeps == [0.1]
    assert client.usage == llm_client.Usage(requests=3, input_tokens=50, output_tokens=18)
    assert requests[-1]["messages"][-1]["role"] == "user"


def test_falls_back_when_provider_does_not_implement_json_mode(monkeypatch, context):
    formats = []

    def transport(request):
        formats.append(json.loads(request.content).get("response_format"))
        if len(formats) == 1:
            return httpx.Response(400, json={"error": {"message": "unsupported response_format"}})
        return response('{"title":"Title","description":"Description"}')

    client = setup_client(monkeypatch, transport)
    try:
        assert client.complete("plan", context, PageMeta, lambda *_: None).title == "Title"
    finally:
        client.close()
    assert formats == [{"type": "json_object"}, None]


def test_dashscope_uses_the_same_openai_sdk_with_its_own_credential(monkeypatch, context):
    requests = []

    def transport(request):
        requests.append(request)
        return response('{"title":"Title","description":"Description"}')

    setup = setup_client(monkeypatch, transport)
    setup.close()
    monkeypatch.setenv("OPENAI_PROVIDER", "dashscope")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dash-test")
    monkeypatch.delenv("DASHSCOPE_BASE_URL", raising=False)
    monkeypatch.setenv("MODEL_NAME", "qwen-plus")
    client = llm_client.OpenAIClient()
    try:
        assert client.complete("draft", context, PageMeta, lambda *_: None).title == "Title"
    finally:
        client.close()
    assert str(requests[0].url) == "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    assert requests[0].headers["Authorization"] == "Bearer dash-test"
    assert json.loads(requests[0].content)["model"] == "qwen-plus"
