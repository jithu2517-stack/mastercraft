"""Cost guardrails, budget tracking, and warnings for the proxy server."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class BudgetTracker:
    """Tracks cumulative cost across a session and enforces caps."""

    max_total_usd: float = 10.0
    max_per_request_usd: float = 2.0
    cost_history: list[dict[str, Any]] = field(default_factory=list)
    _total_spent: float = 0.0

    def estimate_cost(self, model: str, input_tokens: int, expected_output_tokens: int = 1000) -> float:
        pricing = {
            "gpt-4o": (2.50, 10.00),
            "gpt-4o-mini": (0.15, 0.60),
            "gpt-4-turbo": (10.00, 30.00),
            "claude-3-5-sonnet-20241022": (3.00, 15.00),
            "claude-3-haiku-20240307": (0.25, 1.25),
        }
        input_price, output_price = pricing.get(model, (1.0, 5.0))
        return (input_tokens / 1_000_000) * input_price + (expected_output_tokens / 1_000_000) * output_price

    def check_allow(self, estimated_cost: float) -> tuple[bool, str]:
        if estimated_cost > self.max_per_request_usd:
            return False, (
                f"Estimated cost ${estimated_cost:.4f} exceeds per-request cap "
                f"${self.max_per_request_usd:.4f}. Increase --max-cost or use a cheaper model."
            )
        if self._total_spent + estimated_cost > self.max_total_usd:
            return False, (
                f"Estimated cost ${estimated_cost:.4f} would exceed total budget "
                f"${self.max_total_usd:.4f} (${self._total_spent:.4f} already spent)."
            )
        return True, ""

    def record_cost(self, actual_cost: float, model: str, tokens: int) -> None:
        self._total_spent += actual_cost
        self.cost_history.append({
            "timestamp": time.time(),
            "cost_usd": actual_cost,
            "model": model,
            "tokens": tokens,
            "running_total": self._total_spent,
        })

    @property
    def total_spent(self) -> float:
        return self._total_spent

    def summary(self) -> str:
        if not self.cost_history:
            return "No requests yet."
        lines = [
            f"Budget: ${self.max_total_usd:.2f} total, ${self.max_per_request_usd:.2f} per request",
            f"Spent: ${self.total_spent:.4f} across {len(self.cost_history)} requests",
        ]
        return "\n".join(lines)


COST_WARNING = """
╔══════════════════════════════════════════════════════════╗
║  COST WARNING                                           ║
║                                                          ║
║  MasterCraft runs {pass_count} passes per request.       ║
║  This multiplies your API costs by approximately {multiplier}x.   ║
║                                                          ║
║  Estimated cost per request: ${cost_estimate:.4f}        ║
║  Budget cap: ${budget_cap:.2f}                           ║
║                                                          ║
║  Set OPENAI_BASE_URL=http://localhost:{port} in your app ║
╚══════════════════════════════════════════════════════════╝
"""
