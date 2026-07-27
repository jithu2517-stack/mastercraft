"""Evaluation harness: runs MasterCraft against benchmarks and produces comparison tables.

Tests: quick (single-pass), standard (draft→critique→polish), deep (×2 critiques),
and a single-pass baseline (no MasterCraft at all).
"""

from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from typing import Any

from .benchmarks import CONTENT_BENCHMARKS, HUMANEVAL_LITE, WEB_BENCHMARKS


@dataclass
class EvalResult:
    task_id: str
    preset: str
    passed: bool
    score: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)
    latency_ms: float = 0
    estimated_cost_usd: float = 0
    tokens_used: int = 0
    passes_run: int = 0
    failure_reason: str = ""
    critique_found_issues: bool = True


class HumanEvalRunner:
    """Runs code tasks from HumanEval and validates with test suites."""

    def __init__(self, engine_call):
        self.engine_call = engine_call

    async def run_task(self, task: dict, preset: str) -> EvalResult:
        start = time.monotonic()

        try:
            prompt = f"Complete the following Python function. Return ONLY the function body code, no explanation:\n\n{task['prompt']}"
            result = await self.engine_call(prompt, preset)
            code = task["prompt"] + "\n" + result.final_output

            passed, details = self._execute_and_test(code, task)
            score = 1.0 if passed else 0.0

            cost = self._estimate_cost(result)
            critique_empty = (
                "CRITIQUE FOUND NO ISSUES" in (result.critique or "").upper()
                or "no issues" in (result.critique or "").lower()
                or "nothing substanti" in (result.critique or "").lower()
            )

            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=passed,
                score=score,
                details=details,
                latency_ms=(time.monotonic() - start) * 1000,
                estimated_cost_usd=cost,
                tokens_used=getattr(result, "total_tokens", 0),
                passes_run=len(getattr(result, "pass_results", [])),
                failure_reason="" if passed else details.get("error", "test failed"),
                critique_found_issues=not critique_empty if result.critique else False,
            )
        except Exception:
            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=False,
                failure_reason=traceback.format_exc()[:500],
                latency_ms=(time.monotonic() - start) * 1000,
            )

    def _execute_and_test(self, code: str, task: dict) -> tuple[bool, dict]:
        try:
            ns: dict[str, Any] = {}
            exec(code, ns)
            fn = ns.get(task["entry_point"])
            if fn is None:
                return False, {"error": f"Function {task['entry_point']} not found in output"}

            test_code = task["test"]
            ns["candidate"] = fn
            exec(test_code, ns)
            return True, {"tests_passed": "all"}
        except AssertionError as e:
            return False, {"error": f"Assertion failed: {e}"}
        except Exception as e:
            return False, {"error": f"{type(e).__name__}: {e}"}

    def _estimate_cost(self, result) -> float:
        tk = getattr(result, "total_tokens", 0)
        if tk == 0:
            return 0.0
        return (tk / 1_000_000) * 2.50


class ContentEvalRunner:
    """Evaluates content tasks by checking for quality markers and forbidden patterns."""

    def __init__(self, engine_call):
        self.engine_call = engine_call

    async def run_task(self, task: dict, preset: str) -> EvalResult:
        start = time.monotonic()
        try:
            result = await self.engine_call(task["prompt"], preset)
            text = result.final_output.lower()

            quality_hits = sum(
                1 for m in task.get("quality_metrics", []) if m.replace("_", " ") in text
            )
            quality_score = quality_hits / max(len(task.get("quality_metrics", [])), 1)

            forbidden_hits = [f for f in task.get("forbidden", []) if f in text]
            penalty = len(forbidden_hits) * 0.2
            score = max(0.0, quality_score - penalty)
            passed = len(forbidden_hits) == 0 and quality_hits >= len(task.get("quality_metrics", [])) // 2

            critique_empty = (
                "no issues" in (result.critique or "").lower()
                or "nothing" in (result.critique or "").lower()
            )

            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=passed,
                score=round(score, 2),
                details={
                    "quality_hits": quality_hits,
                    "quality_total": len(task.get("quality_metrics", [])),
                    "forbidden_found": forbidden_hits,
                },
                latency_ms=(time.monotonic() - start) * 1000,
                estimated_cost_usd=self._estimate_cost(result),
                tokens_used=getattr(result, "total_tokens", 0),
                passes_run=len(getattr(result, "pass_results", [])),
                critique_found_issues=not critique_empty if result.critique else False,
            )
        except Exception:
            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=False,
                failure_reason=traceback.format_exc()[:500],
            )

    def _estimate_cost(self, result) -> float:
        tk = getattr(result, "total_tokens", 0)
        return (tk / 1_000_000) * 2.50 if tk else 0.0


class WebEvalRunner:
    """Evaluates web tasks by checking for required HTML/CSS elements."""

    def __init__(self, engine_call):
        self.engine_call = engine_call

    async def run_task(self, task: dict, preset: str) -> EvalResult:
        start = time.monotonic()
        try:
            result = await self.engine_call(task["prompt"], preset)
            text = result.final_output.lower()

            element_hits = sum(1 for e in task.get("required_elements", []) if e in text)
            css_hits = sum(1 for c in task.get("required_css", []) if c in text)

            total_required = len(task.get("required_elements", [])) + len(task.get("required_css", []))
            total_hits = element_hits + css_hits
            score = total_hits / max(total_required, 1)
            passed = score >= 0.6

            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=passed,
                score=round(score, 2),
                details={
                    "element_hits": element_hits,
                    "element_total": len(task.get("required_elements", [])),
                    "css_hits": css_hits,
                    "css_total": len(task.get("required_css", [])),
                },
                latency_ms=(time.monotonic() - start) * 1000,
                estimated_cost_usd=self._estimate_cost(result),
                tokens_used=getattr(result, "total_tokens", 0),
                passes_run=len(getattr(result, "pass_results", [])),
            )
        except Exception:
            return EvalResult(
                task_id=task["task_id"],
                preset=preset,
                passed=False,
                failure_reason=traceback.format_exc()[:500],
            )

    def _estimate_cost(self, result) -> float:
        tk = getattr(result, "total_tokens", 0)
        return (tk / 1_000_000) * 2.50 if tk else 0.0


async def run_full_eval(engine_factory, presets=None, task_limit=None) -> dict[str, list[EvalResult]]:
    """Run all benchmarks across all presets. Returns results grouped by domain."""
    if presets is None:
        presets = ["baseline", "quick", "standard", "deep"]

    all_results: dict[str, list[EvalResult]] = {"code": [], "content": [], "web": []}

    code_tasks = HUMANEVAL_LITE[:task_limit] if task_limit else HUMANEVAL_LITE
    content_tasks = CONTENT_BENCHMARKS[:task_limit] if task_limit else CONTENT_BENCHMARKS
    web_tasks = WEB_BENCHMARKS[:task_limit] if task_limit else WEB_BENCHMARKS

    for preset in presets:
        print(f"\n  Running {preset} preset...")

        code_engine = engine_factory("code", preset)
        code_runner = HumanEvalRunner(code_engine)
        for task in code_tasks:
            r = await code_runner.run_task(task, preset)
            all_results["code"].append(r)
            status = "PASS" if r.passed else "FAIL"
            print(f"    {task['task_id']}: {status} ({r.score:.0%}) {r.latency_ms:.0f}ms")

        content_engine = engine_factory("content", preset)
        content_runner = ContentEvalRunner(content_engine)
        for task in content_tasks:
            r = await content_runner.run_task(task, preset)
            all_results["content"].append(r)
            status = "PASS" if r.passed else "FAIL"
            print(f"    {task['task_id']}: {status} ({r.score:.0%})")

        web_engine = engine_factory("web", preset)
        web_runner = WebEvalRunner(web_engine)
        for task in web_tasks:
            r = await web_runner.run_task(task, preset)
            all_results["web"].append(r)
            status = "PASS" if r.passed else "FAIL"
            print(f"    {task['task_id']}: {status} ({r.score:.0%})")

    return all_results


def summarize_results(all_results: dict[str, list[EvalResult]]) -> str:
    """Produce a summary table comparing presets across domains."""
    lines = []
    lines.append("\n" + "=" * 90)
    lines.append("MASTERCRAFT EVALUATION RESULTS")
    lines.append("=" * 90)

    for domain, results in all_results.items():
        if not results:
            continue

        lines.append(f"\n{'─' * 70}")
        lines.append(f"  Domain: {domain.upper()}")
        lines.append(f"{'─' * 70}")
        lines.append(f"  {'Preset':<12} {'Tasks':>6} {'Passed':>7} {'Score':>7} {'Avg Lat':>9} {'Avg Cost':>10} {'Critique Useful':>15}")
        lines.append(f"  {'-' * 66}")

        presets_seen: dict[str, list[EvalResult]] = {}
        for r in results:
            presets_seen.setdefault(r.preset, []).append(r)

        for preset in ["baseline", "quick", "standard", "deep"]:
            if preset not in presets_seen:
                continue
            pr = presets_seen[preset]
            n = len(pr)
            passed = sum(1 for r in pr if r.passed)
            avg_score = sum(r.score for r in pr) / n if n else 0
            avg_lat = sum(r.latency_ms for r in pr) / n if n else 0
            avg_cost = sum(r.estimated_cost_usd for r in pr) / n if n else 0
            critique_useful = sum(1 for r in pr if r.critique_found_issues) if preset != "baseline" else n

            lines.append(
                f"  {preset:<12} {n:>6} {passed:>7} {avg_score:>7.0%} "
                f"{avg_lat:>8.0f}ms ${avg_cost:>8.4f} {critique_useful:>6}/{n}"
            )

    lines.append(f"\n{'─' * 70}")
    lines.append("  FAILURE CASES (critique pass found nothing, or polish made things worse):")
    lines.append(f"{'─' * 70}")

    failure_count = 0
    for domain, results in all_results.items():
        for r in results:
            if r.preset in ("baseline", "quick"):
                continue
            if not r.critique_found_issues and r.preset != "baseline":
                lines.append(f"  [{domain}] {r.task_id} @ {r.preset}: critique found no substantive issues")
                failure_count += 1
            if r.passed is False and r.preset != "baseline":
                lines.append(f"  [{domain}] {r.task_id} @ {r.preset}: FAILED — {r.failure_reason[:120]}")
                failure_count += 1

    if failure_count == 0:
        lines.append("  (no failure cases in this run)")

    lines.append(f"\n{'=' * 90}")
    return "\n".join(lines)
