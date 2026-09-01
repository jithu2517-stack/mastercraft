# Benchmarking MasterCraft

MasterCraft includes a small evaluation harness for development and regression
testing. It does not ship benchmark results or establish a general quality claim.

## Reproducible run

Record the provider, exact model identifiers, preset, date, task-set revision,
temperature, token limit, and whether a response was cached. Keep the machine-
readable output with the run. Run a baseline and each MasterCraft preset against
the same inputs, with repeated trials when the provider is nondeterministic.

```bash
mc eval --provider openai --model <model> --domains code,web,content \
  --presets baseline,quick,standard,deep --output-json
```

## Interpreting results

- Mock-provider results are synthetic pipeline checks, not model-quality results.
- The code, web, and content tasks use different scoring mechanisms; do not merge
  them into a single headline score.
- Report failures, token use, cost estimates, and latency alongside any gains.
- Do not represent HumanEval-inspired fixtures as the official HumanEval benchmark.

## Safety

The code evaluator executes generated code. Only run it for trusted inputs in an
isolated environment appropriate for your risk level.
