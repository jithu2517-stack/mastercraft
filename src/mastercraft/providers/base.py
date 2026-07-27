from __future__ import annotations

import asyncio
import os
from abc import ABC, abstractmethod
from typing import Any


class LLMProvider(ABC):
    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system: str = "",
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> str: ...


class MockProvider(LLMProvider):
    async def generate(self, prompt: str, system: str = "", temperature: float = 0.3, max_tokens: int = 4096) -> str:
        await asyncio.sleep(0.02)
        return (
            f"[MOCK MASTER-LEVEL OUTPUT]\n\n"
            f"This is a mock response demonstrating the 3-pass architecture.\n\n"
            f"System prompt used: {system[:100]}...\n"
            f"User prompt: {prompt[:200]}...\n\n"
            f"In production, this would be a polished, expert-level response "
            f"produced through draft → critique → polish passes."
        )


class OpenAIProvider(LLMProvider):
    def __init__(self, model: str = "gpt-4o", api_key: str | None = None):
        self.model = model
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self._client = None

    def _get_client(self):
        if self._client is None:
            try:
                from openai import AsyncOpenAI
            except ImportError as exc:
                raise ImportError("pip install openai") from exc
            self._client = AsyncOpenAI(api_key=self.api_key)
        return self._client

    async def generate(self, prompt: str, system: str = "", temperature: float = 0.3, max_tokens: int = 4096) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        client = self._get_client()
        response = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""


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

    async def generate(self, prompt: str, system: str = "", temperature: float = 0.3, max_tokens: int = 4096) -> str:
        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            kwargs["system"] = system

        response = await client.messages.create(**kwargs)
        return response.content[0].text if response.content else ""


def get_provider(kind: str = "mock", model: str | None = None, api_key: str | None = None) -> LLMProvider:
    if kind == "openai":
        return OpenAIProvider(model=model or "gpt-4o", api_key=api_key)
    elif kind == "anthropic":
        return AnthropicProvider(model=model or "claude-3-5-sonnet-20241022", api_key=api_key)
    else:
        return MockProvider()
