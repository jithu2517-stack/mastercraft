# MasterCraft

Multi-pass LLM augmentation: draft → critique → polish with structured evaluation, cost guardrails, and optional local code checks.

[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## What it does

MasterCraft wraps your LLM calls in a structured multi-pass loop that forces deliberation, self-critique, and iterative refinement. Instead of a single pass, it runs through draft → critique → polish, applying domain-specific quality frameworks at every stage.

```text
Your prompt
    │
    ▼
[DRAFT]  → Expert prompt with quality checklist
[CRITIQUE] → Reviewer prompt: find every flaw, cite specifics
[POLISH] → Address all critique points, ship it
    │
    ▼
Final output + structured logs (tokens, cost, latency per pass)
```

## Quickstart

```bash
pip install mastercraft

# CLI: standard 3-pass
mc craft "Build a production REST API with auth" --domain code

# CLI: with real provider
export OPENAI_API_KEY="sk-..."
mc craft "Build a landing page" --domain web --provider openai --model gpt-4o

# Drop-in proxy (OpenAI-compatible)
mc serve --port 8080 --provider openai --model gpt-4o

# Run evals
mc eval --domains code,web,content --presets standard,quick,baseline
```

### Python API

```python
from mastercraft import MasterCraftEngine, CraftConfig
from mastercraft.providers import get_provider

provider = get_provider("openai", model="gpt-4o")
critique = get_provider("openai", model="gpt-4o")  # can use stronger model

config = CraftConfig.preset("standard")
config.domain = "code"

engine = MasterCraftEngine(provider.generate, critique.generate, config)
result = await engine.craft("Write a concurrent rate limiter")

print(result.final_output)
print(f"Cost: ${result.total_cost_usd:.4f} | Time: {result.total_time_ms:.0f}ms")
print(f"Draft: {len(result.draft)} chars")
print(f"Critique: {len(result.critique)} chars")
```

### Drop-in proxy

```bash
mc serve --port 8080 --provider openai --model gpt-4o --max-cost 5.0 --auth-token "secret"
```

```python
import openai
client = openai.OpenAI(base_url="http://localhost:8080", api_key="secret")
response = client.chat.completions.create(
    model="anything",  # ignored, uses server config
    messages=[{"role": "user", "content": "Build an API rate limiter"}],
)
print(response.choices[0].message.content)
print(response.mastercraft_meta)  # cost, tokens, passes used
```

## Presets

| Preset | Passes | Adaptive Stop | Use case |
|--------|--------|---------------|----------|
| `baseline` | 1 (draft only) | N/A | Bare model comparison |
| `quick` | 1 (draft) | N/A | Fast iteration, simple queries |
| `standard` | 3 (draft → critique → polish) | Yes | Production quality |
| `deep` | 5 (draft → critique → polish ×2) | Yes | Critical work, complex designs |

## Domains

| Domain | Framework items | What it enforces |
|--------|-----------------|-----------------|
| `code` | 15 | Error handling, type safety, concurrency, edge cases, security |
| `web` | 15 | Responsive, accessible, loading/empty/error states, spacing system |
| `content` | 10 | Hooks, varied paragraphs, concrete examples, no AI filler |
| `design` | 8 | Typography scale, color system, premium feel, micro-interactions |
| `architecture` | 12 | Tradeoffs, failure modes, scaling plan, cost considerations |
| `default` | — | General expert quality across any domain (no domain-specific checklist) |

## Architecture

```
mastercraft/
├── engine/
│   └── orchestrator.py   # Multi-pass loop, adaptive stop, cost estimation
├── providers/
│   └── base.py           # OpenAI, Anthropic, Mock providers with timeouts
├── sandbox/
│   └── executor.py       # subprocess-based code execution, lint, typecheck
├── guardrails/
│   └── cost.py           # BudgetTracker: per-request and total cost caps
├── plugins/
│   └── registry.py       # Custom domain plugins via YAML or Python
├── eval/
│   ├── benchmarks.py     # HumanEval-lite, web, content benchmarks
│   └── runner.py         # Eval harness with structured results
├── cli/
│   └── main.py           # CLI: craft, serve, eval commands
└── api.py                # FastAPI proxy with budget/auth integration
```

## Key features

**Mixed-model pipelines.** Draft with gpt-4o-mini, critique with gpt-4o. The critique model is often more important than the draft model for quality gains.

**Adaptive stopping.** If the critique pass finds nothing to fix, the polish pass is skipped — saves cost and latency.

**Cost guardrails.** Set `--max-cost` (total budget) and `--max-per-request`. Proxy mode warns loudly when costs approach limits.

**Local code checks.** For `code` domain, the optional verifier runs tests, `ruff`, and `mypy` in a local subprocess. It is a convenience check, not a security sandbox.

**Proxy auth.** Bearer token via `--auth-token`. Endpoint stays closed unless intentionally opened.

**Plugin system.** Register custom domains with YAML or Python. Add your own quality checklists and system prompts.

**Structured logging.** Every pass logs: model, tokens_in, tokens_out, latency_ms, cost_usd, errors, retries.

## Evaluation status

The included evaluation tasks are a harness, not published evidence that one preset
or model outperforms another. The mock provider produces synthetic output and is
useful only for exercising the pipeline. Run the harness with a named provider,
model, task set, and saved JSON output before making performance claims. See
[BENCHMARKING.md](BENCHMARKING.md) for a reproducible protocol and reporting rules.

## Limitations (honest)

**Quality gains are not guaranteed.** On some tasks, the critique pass finds nothing actionable, and the polish pass produces output indistinguishable from the draft. Adaptive stopping helps, but the overhead is still wasted.

**Cost multiplies with passes.** Standard mode costs roughly 3× a single call. The tradeoff only makes sense when quality matters more than cost in a specific narrow way, or when using cheap draft models with expensive critique models (mixed-model pipelines).

**Mock evals are synthetic.** The benchmark scores above use a mock provider that returns synthetic responses. Real evals with actual models are in progress; scores will differ.

**Critique quality depends on the model.** A weak critique model produces shallow feedback ("add more comments"), making the polish pass useless. The critique model should be stronger than the draft model.

**Domain frameworks are static.** The 6 built-in domains have hand-written checklists. They don't adapt to your specific use case. Use the plugin system to customize.

**Proxy adds latency.** 3-pass mode adds 3 round-trips to the LLM. For real-time applications, use `baseline` or `quick` presets (single pass) — you still get the domain framework but no critique/polish.

**No streaming support.** The proxy buffers the entire output before returning. Not suitable for chat UIs that need token-by-token streaming.

**Sandbox has limited scope.** `CodeSandbox` runs `python3` in a subprocess with `resource.setrlimit` caps. It does not use Docker or full VM isolation. Do not run untrusted code in production without additional sandboxing.

**No concurrent request optimization in proxy.** Each request runs the full pipeline sequentially. Multiple concurrent users will experience compounding latency.

## Running evals

```bash
# Against mock provider (synthetic, fast)
mc eval --domains code --presets baseline,standard,deep

# Against real provider
mc eval --domains code,web --presets standard,deep --provider openai --model gpt-4o-mini
```

The current tasks include five HumanEval-inspired coding exercises, three web
requirements checks, and two content checks. They are small developer fixtures,
not a statistically representative benchmark.

## Development

```bash
pip install -e '.[dev]'
ruff check .      # Lint
python3 -m pytest tests/ -v  # Tests
```

## License

MIT
