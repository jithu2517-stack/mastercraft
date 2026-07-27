"""Core engine with pydantic config, structured logging, mixed-model pipelines,
adaptive stopping, and cost tracking."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from pydantic import BaseModel, Field, field_validator

from mastercraft.plugins.registry import merge_plugin_into_context
from mastercraft.prompts.system import (
    CRITIQUE_PROMPT,
    DOMAIN_FRAMEWORKS,
    MASTER_SYSTEM_PROMPTS,
    POLISH_PROMPT,
)
from mastercraft.sandbox.executor import SandboxResult, verify_code


class CraftConfig(BaseModel):
    domain: str = Field(default="default", description="Domain: code, web, content, design, architecture")
    passes: list[str] = Field(default_factory=lambda: ["draft", "critique", "polish"])
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)
    max_tokens: int = Field(default=4096, ge=1, le=128000)
    draft_model: str = Field(default="gpt-4o", description="Model for draft pass")
    critique_model: str | None = Field(default=None, description="Model for critique pass (defaults to draft_model)")
    polish_model: str | None = Field(default=None, description="Model for polish pass (defaults to draft_model)")
    adaptive_stop: bool = Field(default=True, description="Skip polish if critique finds nothing")
    max_cost_usd: float = Field(default=5.0, description="Hard cap on total cost per craft call")
    timeout_seconds: float = Field(default=180.0)
    max_retries: int = Field(default=2)
    seed: int | None = Field(default=None)

    @field_validator("domain")
    @classmethod
    def validate_domain(cls, v: str) -> str:
        valid = {"default", "web", "code", "content", "design", "architecture"}
        if v not in valid:
            raise ValueError(f"domain must be one of {valid}, got '{v}'")
        return v

    @classmethod
    def preset(cls, name: str) -> CraftConfig:
        presets = {
            "baseline": cls(passes=["draft"]),
            "quick": cls(passes=["draft"]),
            "standard": cls(passes=["draft", "critique", "polish"]),
            "deep": cls(passes=["draft", "critique", "polish", "critique", "polish"]),
        }
        return presets.get(name, cls())


@dataclass
class PassLog:
    name: str
    model: str
    tokens_input: int = 0
    tokens_output: int = 0
    latency_ms: float = 0
    cost_usd: float = 0
    error: str | None = None
    retries: int = 0
    output_length: int = 0


@dataclass
class CraftResult:
    final_output: str = ""
    draft: str = ""
    critique: str = ""
    pass_logs: list[PassLog] = field(default_factory=list)
    total_time_ms: float = 0
    total_tokens: int = 0
    total_cost_usd: float = 0
    model_used: str = ""
    domain: str = ""
    adaptive_stop_triggered: bool = False
    critique_found_issues: bool = True
    sandbox_result: SandboxResult | None = None


class MasterCraftEngine:
    """Orchestrates draft → critique → polish with structured logging."""

    def __init__(
        self,
        llm_provider: Callable,
        critique_provider: Callable | None = None,
        config: CraftConfig | None = None,
    ):
        self.llm_provider = llm_provider
        self.critique_provider = critique_provider or llm_provider  # fallback to same model
        self.config = config or CraftConfig()
        self._outputs: dict[str, str] = {}

    async def craft(self, user_prompt: str) -> CraftResult:
        config = self.config
        result = CraftResult(model_used=config.draft_model, domain=config.domain)
        start_time = time.monotonic()
        cumulative_cost = 0.0

        context = self._build_context(user_prompt, config.domain)
        current_output = ""

        for pass_name in config.passes:
            if cumulative_cost >= config.max_cost_usd:
                result.pass_logs.append(PassLog(
                    name=pass_name, model="", error="cost_cap_exceeded"
                ))
                break

            if result.adaptive_stop_triggered:
                break

            pass_log = await self._run_pass(
                pass_name, current_output, user_prompt, context, result, config
            )
            result.pass_logs.append(pass_log)
            cumulative_cost += pass_log.cost_usd

            if pass_log.error:
                result.final_output = current_output or pass_log.error
                break

            if pass_name == "draft":
                current_output = pass_log.output_length and (await self._read_output(pass_log)) or ""
                result.draft = current_output

            elif pass_name == "critique":
                result.critique = pass_log.output_length and (await self._read_output(pass_log)) or ""
                if config.adaptive_stop and self._critique_is_empty(result.critique):
                        result.adaptive_stop_triggered = True
                        result.critique_found_issues = False

            elif pass_name == "polish":
                current_output = pass_log.output_length and (await self._read_output(pass_log)) or ""

        result.final_output = current_output
        result.total_time_ms = (time.monotonic() - start_time) * 1000
        result.total_tokens = sum(log.tokens_input + log.tokens_output for log in result.pass_logs)
        result.total_cost_usd = sum(log.cost_usd for log in result.pass_logs)

        if config.domain == "code" and result.final_output:
            result.sandbox_result = verify_code(
                result.final_output, test_code=None, run_lint=True, run_typecheck=True
            )

        return result

    async def _run_pass(
        self,
        pass_name: str,
        current_output: str,
        user_prompt: str,
        context: dict,
        result: CraftResult,
        config: CraftConfig,
    ) -> PassLog:
        log = PassLog(name=pass_name, model=config.draft_model)

        if pass_name == "draft":
            provider = self.llm_provider
            model = config.draft_model
            prompt = self._build_draft_prompt(user_prompt, context)
            system = context.get("system_prompt", MASTER_SYSTEM_PROMPTS["default"])

        elif pass_name == "critique":
            provider = self.critique_provider
            model = config.critique_model or config.draft_model
            log.model = model
            prompt = CRITIQUE_PROMPT.replace("{output}", current_output)
            system = "You are a brutally honest senior reviewer. Be specific, cite line numbers and concrete examples. Find every flaw."

        elif pass_name == "polish":
            provider = self.llm_provider
            model = config.polish_model or config.draft_model
            log.model = model
            prev_critique = result.critique or "No critique available."
            prompt = POLISH_PROMPT.replace("{critique}", prev_critique).replace("{output}", current_output)
            system = context.get("system_prompt", MASTER_SYSTEM_PROMPTS["default"])

        else:
            return PassLog(name=pass_name, model="", error=f"unknown pass: {pass_name}")

        for attempt in range(config.max_retries + 1):
            try:
                t0 = time.monotonic()
                response = await provider(
                    prompt,
                    system=system,
                    temperature=config.temperature,
                    max_tokens=config.max_tokens,
                    model=model,
                    timeout=config.timeout_seconds,
                )
                latency = (time.monotonic() - t0) * 1000
                tokens = getattr(response, "tokens_input", 0), getattr(response, "tokens_output", 0)
                cost = self._estimate_cost(model, tokens[0], tokens[1])

                log.tokens_input = tokens[0]
                log.tokens_output = tokens[1]
                log.latency_ms = latency
                log.cost_usd = cost
                log.retries = attempt

                if hasattr(response, "text"):
                    log.output_length = len(response.text)
                    self._outputs[pass_name] = response.text
                elif isinstance(response, str):
                    log.output_length = len(response)
                    self._outputs[pass_name] = response

                return log

            except Exception as exc:
                if attempt < config.max_retries:
                    await asyncio_sleep(min(2 ** attempt, 30))
                    continue
                log.error = f"{type(exc).__name__}: {exc}"
                log.retries = attempt
                return log

        return log

    async def _read_output(self, log: PassLog) -> str:
        return self._outputs.get(log.name, "")

    def _critique_is_empty(self, critique: str) -> bool:
        if not critique:
            return True
        lower = critique.lower()
        empty_indicators = [
            "no issues found", "nothing to critique", "no flaws",
            "no substantive", "looks good", "well done", "no improvements",
            "perfect", "excellent work", "no errors",
        ]
        return any(indicator in lower for indicator in empty_indicators)

    def _build_context(self, user_prompt: str, domain: str) -> dict:
        system_prompt = MASTER_SYSTEM_PROMPTS.get(domain, MASTER_SYSTEM_PROMPTS["default"])
        framework = DOMAIN_FRAMEWORKS.get(domain, {})
        context = {"system_prompt": system_prompt, "domain": domain, "has_framework": bool(framework)}

        if framework:
            checklist_text = "\n".join(f"- {item}" for item in framework.get("checklist", []))
            antipattern_text = "\n".join(f"- {item}" for item in framework.get("anti_patterns", []))
            context["system_prompt"] += f"""

QUALITY CHECKLIST (must satisfy ALL):
{checklist_text}

ANTI-PATTERNS TO AVOID:
{antipattern_text}"""
            context["checklist_text"] = checklist_text
            context["antipattern_text"] = antipattern_text

        context = merge_plugin_into_context(domain, context)
        return context

    def _build_draft_prompt(self, user_prompt: str, context: dict) -> str:
        domain = context.get("domain", "default")
        prompt = user_prompt

        checklist_text = context.get("checklist_text", "")
        if checklist_text:
            prompt += f"\n\nBefore outputting, verify against:\n{checklist_text}"
        else:
            framework = DOMAIN_FRAMEWORKS.get(domain, {})
            checklist_items = framework.get("checklist", [])
            if checklist_items:
                prompt += f"\n\nBefore outputting, verify against:\n{chr(10).join(f'{i+1}. {item}' for i, item in enumerate(checklist_items))}"

        return prompt

    def _estimate_cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        pricing = {
            "gpt-4o": (2.50, 10.00),
            "gpt-4o-mini": (0.15, 0.60),
            "gpt-4-turbo": (10.00, 30.00),
            "gpt-3.5-turbo": (0.50, 1.50),
            "claude-3-5-sonnet-20241022": (3.00, 15.00),
            "claude-3-haiku-20240307": (0.25, 1.25),
        }
        input_price, output_price = pricing.get(model, (1.0, 5.0))
        return (input_tokens / 1_000_000) * input_price + (output_tokens / 1_000_000) * output_price


async def asyncio_sleep(seconds: float) -> None:
    import asyncio as _asyncio
    await _asyncio.sleep(seconds)
