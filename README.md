# MasterCraft

**Makes any LLM output at the level of a top engineer who spent months on the work.** Not surface-level editing — a 3-pass expert augmentation system that wraps your AI calls with senior-level deliberation, honest self-critique, and iterative refinement.

[![Tests](https://img.shields.io/badge/tests-19%20passed-brightgreen)](https://github.com/jithu2517-stack/mastercraft)
[![Python](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

## How it works

Instead of a single pass, MasterCraft runs your prompt through **3 expert passes**:

```
Your prompt
    │
    ▼
┌─────────────────────────────────┐
│ PASS 1: DRAFT                   │
│ "You are a world-class expert.  │
│  Build the best possible        │
│  solution. Verify against       │
│  15-point quality checklist."   │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│ PASS 2: CRITIQUE                │
│ "You are a brutally honest      │
│  senior reviewer. Find every    │
│  flaw, weakness, missed edge    │
│  case. Rate 1-10 on 4 axes."    │
└──────────────┬──────────────────┘
               ▼
┌─────────────────────────────────┐
│ PASS 3: POLISH                  │
│ "Address every critique point.  │
│  This is the version that ships.│
│  Production-ready. Flawless."   │
└──────────────┬──────────────────┘
               ▼
         Expert output
```

This makes even weaker models produce work that looks like a principal engineer built it — because the system _forces_ deliberation, critique, and refinement.

## Domains

MasterCraft has specialized quality frameworks for 6 domains:

| Domain | Checklist | What it enforces |
|--------|-----------|-----------------|
| `code` | 15 items | Error handling, type safety, N+1 queries, race conditions, security |
| `web` | 15 items | Responsive, accessibility, loading states, hover states, spacing system |
| `content` | 10 items | Hooks, varied paragraphs, concrete examples, no AI clichés |
| `design` | Visual standards | Typography scale, color system, premium feel, micro-interactions |
| `architecture` | Decision framework | Tradeoffs, failure modes, scaling plan, cost considerations |
| `default` | Core standards | General expert quality across any domain |

Each domain includes a **checklist** the model must verify against and **anti-patterns** it's explicitly told to avoid.

## Install

```bash
pip install mastercraft
```

## Usage

### CLI

```bash
# Standard 3-pass (draft → critique → polish)
mc craft "Build a production REST API with auth" --domain code

# Quick single-pass (faster, less refined)
mc craft "Write a blog post about Rust" --domain content --preset quick

# Deep 5-pass (draft → critique → polish → critique → polish)
mc craft "Design a distributed task queue" --domain architecture --preset deep

# With real models (needs API keys)
export OPENAI_API_KEY="sk-..."
mc craft "Build a responsive dashboard" --domain web --provider openai --model gpt-4o
```

### Python Library

```python
from mastercraft import MasterCraftEngine, CraftConfig
from mastercraft.providers import get_provider

provider = get_provider("openai", model="gpt-4o")

config = CraftConfig.preset("standard")
config.domain = "web"

engine = MasterCraftEngine(provider.generate, config)
result = await engine.craft("Build a landing page for a SaaS product")

print(result.final_output)   # The polished, production-ready output
print(result.draft)          # The initial draft
print(result.critique)       # The reviewer's honest feedback
```

### Drop-in Proxy Server

```bash
mc serve --port 8080 --domain code --preset standard
```

Then set `OPENAI_BASE_URL=http://localhost:8080` in any OpenAI-compatible app. Every request gets the 3-pass treatment.

```python
import openai
client = openai.OpenAI(base_url="http://localhost:8080")
# This response went through draft → critique → polish
response = client.chat.completions.create(
    model="gpt-4o",
    messages=[{"role": "user", "content": "Build an API rate limiter"}],
)
```

### Direct API

```
POST http://localhost:8080/craft
{
    "prompt": "Build a responsive navigation bar",
    "domain": "web",
    "preset": "standard"
}
```

## Architecture

```
MasterCraft wraps your LLM call in a 3-pass loop

  ┌──────────────────────────────────────┐
  │          MasterCraft Engine          │
  │                                      │
  │  ┌────────┐  ┌──────────┐  ┌───────┐│
  │  │ DRAFT  │→│ CRITIQUE │→│ POLISH ││
  │  │ expert │  │ reviewer │  │ final  ││
  │  │ prompt │  │  prompt  │  │ output ││
  │  └────────┘  └──────────┘  └───────┘│
  │       ↑            ↑            ↑    │
  │       └────────────┴────────────┘    │
  │           Domain-specific            │
  │        quality frameworks applied    │
  └──────────────────────────────────────┘
```

## Presets

| Preset | Passes | Use case |
|--------|--------|----------|
| `quick` | 1 (draft only) | Fast iteration, simple queries |
| `standard` | 3 (draft → critique → polish) | Production-quality output |
| `deep` | 5 (×2 critique-polish cycles) | Critical work, complex designs |

## Why 3 passes matters

A single-pass LLM call produces the first thing it thinks of. With 3 passes:

1. **Draft** forces expert-level initial output with a checklist — better than default
2. **Critique** catches things the first pass missed — edge cases, weak reasoning, missing polish
3. **Polish** addresses every critique point — producing output that actually shipped

Net result: output quality jumps significantly, especially with weaker models. The self-critique loop catches what the model would otherwise miss.

## License

MIT
