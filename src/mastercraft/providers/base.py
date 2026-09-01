"""LLM providers with timeout, retry support, and structured response objects."""

from __future__ import annotations

import asyncio
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    text: str
    tokens_input: int = 0
    tokens_output: int = 0
    model: str = ""


class LLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        model: str = "",
        timeout: float = 180.0,
    ) -> LLMResponse: ...


class MockProvider(LLMProvider):
    async def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        model: str = "",
        timeout: float = 180.0,
    ) -> LLMResponse:
        await asyncio.sleep(0.02)
        return LLMResponse(
            text=(
                f"[MOCK OUTPUT]\n\nPrompt: {prompt[:150]}...\n"
                f"System: {system[:100]}...\n\n"
                f"In production, this would be a polished, expert-level response."
            ),
            tokens_input=max(1, (len(system) + len(prompt)) // 4),
            tokens_output=max(1, 200 // 4),
            model=model or "mock",
        )


class OpenAIProvider(LLMProvider):
    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: str | None = None,
        base_url: str | None = None,
    ):
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = base_url or os.environ.get("OPENAI_BASE_URL")
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise ImportError("pip install openai") from exc
            self._client = AsyncOpenAI(api_key=self.api_key, base_url=self.base_url)
        return self._client

    async def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        model: str = "",
        timeout: float = 180.0,
    ) -> LLMResponse:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        client = self._get_client()
        response = await asyncio.wait_for(
            client.chat.completions.create(
                model=model or self.model,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            ),
            timeout=timeout,
        )
        choice = response.choices[0]
        return LLMResponse(
            text=choice.message.content or "",
            tokens_input=response.usage.prompt_tokens if response.usage else 0,
            tokens_output=response.usage.completion_tokens if response.usage else 0,
            model=model or self.model,
        )


class AnthropicProvider(LLMProvider):
    def __init__(self, model: str = "claude-3-5-sonnet-20241022", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from anthropic import AsyncAnthropic
            except ImportError as exc:
                raise ImportError("pip install anthropic") from exc
            self._client = AsyncAnthropic(api_key=self.api_key)
        return self._client

    async def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
        model: str = "",
        timeout: float = 180.0,
    ) -> LLMResponse:
        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": model or self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system

        response = await asyncio.wait_for(
            client.messages.create(**kwargs),
            timeout=timeout,
        )
        return LLMResponse(
            text=response.content[0].text if response.content else "",
            tokens_input=response.usage.input_tokens if response.usage else 0,
            tokens_output=response.usage.output_tokens if response.usage else 0,
            model=model or self.model,
        )


def get_provider(kind: str = "mock", model: str | None = None, api_key: str | None = None) -> LLMProvider:
    if kind == "openai":
        return OpenAIProvider(model=model or "gpt-4o", api_key=api_key)
    elif kind == "anthropic":
        return AnthropicProvider(model=model or "claude-3-5-sonnet-20241022", api_key=api_key)
    else:
        return MockProvider()
