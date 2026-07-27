from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from mastercraft.prompts.system import (
    CRITIQUE_PROMPT,
    DOMAIN_FRAMEWORKS,
    MASTER_SYSTEM_PROMPTS,
    POLISH_PROMPT,
)


@dataclass
class CraftConfig:
    domain: str = "default"
    passes: list[str] = field(default_factory=lambda: ["draft", "critique", "polish"])
    temperature: float = 0.3
    max_tokens: int = 4096
    model: str = "gpt-4o"
    track_timing: bool = True

    @classmethod
    def preset(cls, name: str) -> "CraftConfig":
        presets = {
            "quick": cls(passes=["draft"]),
            "standard": cls(passes=["draft", "critique", "polish"]),
            "deep": cls(passes=["draft", "critique", "polish", "critique", "polish"]),
        }
        return presets.get(name, cls())


@dataclass
class CraftResult:
    final_output: str = ""
    draft: str = ""
    critique: str = ""
    pass_results: list[dict] = field(default_factory=list)
    total_time_ms: float = 0
    total_tokens: int = 0
    model_used: str = ""
    domain: str = ""


class MasterCraftEngine:
    def __init__(
        self,
        llm_call: Callable,
        config: CraftConfig | None = None,
    ):
        self.llm_call = llm_call
        self.config = config or CraftConfig()

    async def craft(self, user_prompt: str) -> CraftResult:
        config = self.config
        result = CraftResult(model_used=config.model, domain=config.domain)
        start_time = time.monotonic()

        context = self._build_context(user_prompt, config.domain)

        current_output = ""

        for pass_name in config.passes:
            pass_start = time.monotonic()

            if pass_name == "draft":
                prompt = self._build_draft_prompt(user_prompt, context)
                current_output = await self.llm_call(
                    prompt,
                    system=context.get("system_prompt", MASTER_SYSTEM_PROMPTS["default"]),
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                )
                result.draft = current_output
                result.pass_results.append({
                    "pass": "draft",
                    "output": current_output,
                    "time_ms": (time.monotonic() - pass_start) * 1000,
                })

            elif pass_name == "critique":
                critique = await self.llm_call(
                    CRITIQUE_PROMPT.replace("{output}", current_output),
                    system="You are a brutally honest senior reviewer. Be specific, be merciless, find every flaw.",
                    temperature=0.2,
                    max_tokens=min(config.max_tokens, 2048),
                )
                result.critique = critique
                result.pass_results.append({
                    "pass": "critique",
                    "output": critique,
                    "time_ms": (time.monotonic() - pass_start) * 1000,
                })

            elif pass_name == "polish":
                prev_critique = result.critique or "No critique available."
                polish_prompt = POLISH_PROMPT.replace(
                    "{critique}", prev_critique
                ).replace("{output}", current_output)
                current_output = await self.llm_call(
                    polish_prompt,
                    system=context.get("system_prompt", MASTER_SYSTEM_PROMPTS["default"]),
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                )
                result.pass_results.append({
                    "pass": "polish",
                    "output": current_output,
                    "time_ms": (time.monotonic() - pass_start) * 1000,
                })

        result.final_output = current_output
        result.total_time_ms = (time.monotonic() - start_time) * 1000
        return result

    def _build_context(self, user_prompt: str, domain: str) -> dict:
        system_prompt = MASTER_SYSTEM_PROMPTS.get(domain, MASTER_SYSTEM_PROMPTS["default"])
        framework = DOMAIN_FRAMEWORKS.get(domain, {})

        if framework:
            checklist_text = "\n".join(f"- {item}" for item in framework.get("checklist", []))
            antipattern_text = "\n".join(f"- {item}" for item in framework.get("anti_patterns", []))
            system_prompt += f"""

QUALITY CHECKLIST (every output must satisfy ALL of these):
{checklist_text}

ANTI-PATTERNS TO ABSOLUTELY AVOID:
{antipattern_text}

Your output will be evaluated against these standards. Every item unchecked is a failure."""

        return {
            "system_prompt": system_prompt,
            "domain": domain,
            "has_framework": bool(framework),
        }

    def _build_draft_prompt(self, user_prompt: str, context: dict) -> str:
        domain = context.get("domain", "default")
        framework = DOMAIN_FRAMEWORKS.get(domain, {})

        prompt = user_prompt

        if framework:
            checklist_items = framework.get("checklist", [])
            prompt += f"""

Before you output, mentally verify against these standards:
{chr(10).join(f'{i+1}. {item}' for i, item in enumerate(checklist_items))}

After your output, include a brief "Quality Self-Check" section noting any standards you chose to deviate from and why."""

        return prompt
