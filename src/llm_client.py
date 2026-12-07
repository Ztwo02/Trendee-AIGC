"""OpenAI-compatible structured requests, retries and usage tracking."""

import json
import math
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TypeVar

import openai
from dotenv import load_dotenv
from pydantic import BaseModel, ValidationError

from .prompts import BOUNDARY, STAGE_PROMPTS, PromptData, Stage

Response = TypeVar("Response", bound=BaseModel)
RetryNotice = Callable[[str, int, str], None]


class LLMError(RuntimeError):
    """A provider/configuration error suitable for the CLI and SSE stream."""


@dataclass
class Usage:
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class LanguageModel(Protocol):
    usage: Usage

    def complete(
        self, stage: Stage, data: PromptData, model: type[Response], notice: RetryNotice
    ) -> Response: ...


@dataclass(frozen=True)
class ProviderSettings:
    """Connection settings for the standard OpenAI SDK."""

    name: str
    api_key: str = field(repr=False)
    model: str
    base_url: str | None


def provider_settings() -> ProviderSettings:
    load_dotenv(Path(".env"), override=False)
    model = os.getenv("MODEL_NAME", "").strip()
    if os.getenv("OPENAI_PROVIDER", "").strip().casefold() == "dashscope":
        return ProviderSettings(
            name="dashscope",
            api_key=os.getenv("DASHSCOPE_API_KEY", "").strip(),
            model=model or "qwen-plus",
            base_url=os.getenv("DASHSCOPE_BASE_URL", "").strip()
            or "https://dashscope.aliyuncs.com/compatible-mode/v1",
        )
    return ProviderSettings(
        name="openai-compatible",
        api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        model=model,
        base_url=os.getenv("OPENAI_BASE_URL", "").strip() or None,
    )


def live_configured() -> bool:
    settings = provider_settings()
    return bool(settings.api_key and settings.model)


class OpenAIClient:
    def __init__(self):
        settings = provider_settings()
        if not settings.api_key or not settings.model:
            raise LLMError(
                "Set OPENAI_API_KEY and MODEL_NAME, or select OPENAI_PROVIDER=dashscope "
                "with DASHSCOPE_API_KEY. Use --mock for an offline run."
            )
        try:
            timeout = float(os.getenv("OPENAI_TIMEOUT_SECONDS", "90"))
            if not math.isfinite(timeout) or timeout <= 0:
                raise ValueError
        except ValueError:
            raise LLMError("OPENAI_TIMEOUT_SECONDS must be a positive finite number.") from None
        self._model = settings.model
        self._json_mode = os.getenv("OPENAI_JSON_MODE", "true").casefold() not in {"0", "false", "no"}
        self._client = openai.OpenAI(
            api_key=settings.api_key,
            base_url=settings.base_url,
            max_retries=0,
            timeout=timeout,
        )
        self.usage = Usage()

    def close(self) -> None:
        self._client.close()

    def _request(self, messages: list[dict[str, str]], notice: RetryNotice) -> str:
        for attempt in range(1, 5):
            self.usage.requests += 1
            options = {"response_format": {"type": "json_object"}} if self._json_mode else {}
            try:
                result = self._client.chat.completions.create(
                    model=self._model, messages=messages, **options
                )
            except (openai.APIConnectionError, openai.APIStatusError) as error:
                status = getattr(error, "status_code", None)
                if (
                    status in {400, 422}
                    and self._json_mode
                    and any(hint in str(error).casefold() for hint in ("response_format", "json mode"))
                ):
                    self._json_mode = False
                    notice("provider_format", attempt, "Retrying without provider JSON mode.")
                    continue
                transient = status is None or status in {408, 409, 429} or status >= 500
                public = f"Provider returned HTTP {status}." if status else "Provider connection failed."
                if attempt == 4 or not transient:
                    raise LLMError(public) from None
                delay = _retry_delay(error, attempt)
                notice("provider_backoff", attempt, f"{public} Retrying in {delay:.1f}s.")
                time.sleep(delay)
                continue
            if result.usage:
                self.usage.input_tokens += result.usage.prompt_tokens or 0
                self.usage.output_tokens += result.usage.completion_tokens or 0
            if not result.choices:
                return ""
            return result.choices[0].message.content or ""
        raise LLMError("Provider did not return a response after retrying.")

    def complete(
        self, stage: Stage, data: PromptData, model: type[Response], notice: RetryNotice
    ) -> Response:
        messages = [
            {"role": "system", "content": BOUNDARY + "\n" + STAGE_PROMPTS[stage]},
            {"role": "user", "content": json.dumps({
                "response_schema": model.model_json_schema(),
                "data": data.model_dump(mode="json", exclude_none=True),
            }, ensure_ascii=False)},
        ]
        for attempt in range(1, 4):
            raw = self._request(messages, notice)
            fenced = re.fullmatch(r"\s*\x60{3}(?:json)?\s*(.*?)\s*\x60{3}\s*", raw, re.DOTALL | re.IGNORECASE)
            try:
                return model.model_validate_json(fenced[1] if fenced else raw)
            except ValidationError as error:
                if attempt == 3:
                    break
                problems = [
                    {"location": item["loc"], "error": item["type"]}
                    for item in error.errors(include_url=False, include_context=False, include_input=False)
                ]
                notice("structured_output", attempt, "Repairing JSON that did not match the response schema.")
                messages += [
                    {"role": "assistant", "content": raw},
                    {"role": "user", "content": (
                        "Return the entire corrected JSON object matching the original schema. "
                        f"Validation errors: {json.dumps(problems)}"
                    )},
                ]
        raise LLMError(f"Provider did not return valid structured output for {stage}.")


def _retry_delay(error: Exception, attempt: int) -> float:
    response = getattr(error, "response", None)
    retry_after = response.headers.get("Retry-After") if response is not None else None
    if retry_after:
        try:
            seconds = float(retry_after)
            if math.isfinite(seconds) and seconds >= 0:
                return min(seconds, 30.0)
        except ValueError:
            pass
    return 0.7 * 2 ** (attempt - 1) + random.uniform(0, 0.35)
