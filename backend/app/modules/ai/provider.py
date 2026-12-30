import asyncio
from dataclasses import dataclass
from time import monotonic
from typing import Protocol

import httpx


class LLMProviderError(Exception):
    pass


@dataclass(slots=True)
class LLMResult:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int


class LLMProvider(Protocol):
    async def generate_json(
        self, system_prompt: str, user_prompt: str
    ) -> LLMResult: ...


class GroqProvider:
    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: int = 30,
        max_retries: int = 2,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries

    async def generate_json(self, system_prompt: str, user_prompt: str) -> LLMResult:
        if not self.api_key:
            raise LLMProviderError("GROQ_API_KEY is not configured.")
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            start = monotonic()
            try:
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    resp = await client.post(url, headers=headers, json=payload)
                if (
                    resp.status_code in (429, 500, 502, 503, 504)
                    and attempt < self.max_retries
                ):
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
                if resp.status_code >= 400:
                    raise LLMProviderError(
                        f"Groq API returned HTTP {resp.status_code}."
                    )
                data = resp.json()
                content = str(data["choices"][0]["message"]["content"])
                usage = data.get("usage", {})
                return LLMResult(
                    content=content,
                    provider="groq",
                    model=self.model,
                    prompt_tokens=int(usage.get("prompt_tokens", 0)),
                    completion_tokens=int(usage.get("completion_tokens", 0)),
                    latency_ms=int((monotonic() - start) * 1000),
                )
            except (
                httpx.HTTPError,
                KeyError,
                IndexError,
                ValueError,
                TypeError,
                AttributeError,
            ) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
                    continue
        raise LLMProviderError(
            f"LLM provider request failed: {type(last_exc).__name__}"
        )


class MockLLMProvider:
    """Deterministic provider for automated tests and offline evaluation."""

    def __init__(self, responses: list[str] | None = None) -> None:
        self.responses = list(responses or [])
        self.calls: list[tuple[str, str]] = []

    async def generate_json(self, system_prompt: str, user_prompt: str) -> LLMResult:
        self.calls.append((system_prompt, user_prompt))
        if not self.responses:
            raise LLMProviderError("MockLLMProvider has no configured responses.")
        content = self.responses.pop(0)
        return LLMResult(
            content=content,
            provider="mock",
            model="mock-model",
            prompt_tokens=120,
            completion_tokens=180,
            latency_ms=15,
        )
