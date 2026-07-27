from __future__ import annotations

import asyncio
import sys

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from mastercraft.engine.orchestrator import CraftConfig, MasterCraftEngine
from mastercraft.providers.base import get_provider

console = Console()


@click.group()
def main():
    """MasterCraft — Multi-pass LLM augmentation with eval-backed quality.

    Runs draft → critique → polish with structured logging, cost tracking,
    adaptive stopping, and sandboxed code verification.
    """


@main.command()
@click.argument("prompt", required=False)
@click.option("--domain", "-d", default="default",
              type=click.Choice(["default", "web", "code", "content", "design", "architecture"]))
@click.option("--preset", "-p", default="standard",
              type=click.Choice(["baseline", "quick", "standard", "deep"]))
@click.option("--provider", default="mock", type=click.Choice(["mock", "openai", "anthropic"]))
@click.option("--model", "-m", default=None, help="Model for draft pass")
@click.option("--critique-model", default=None, help="Model for critique pass (stronger recommended)")
@click.option("--temperature", "-t", type=float, default=0.3)
@click.option("--max-tokens", type=int, default=4096)
@click.option("--max-cost", type=float, default=5.0, help="Hard cap on total cost (USD)")
@click.option("--no-adaptive", is_flag=True, help="Disable adaptive stopping")
@click.option("--file", "-f", "input_file", type=click.Path(exists=True))
@click.option("--stdin", "from_stdin", is_flag=True)
@click.option("--verbose", "-v", is_flag=True, help="Show draft, critique, and per-pass cost")
def craft(
    prompt: str | None, domain: str, preset: str, provider: str, model: str | None,
    critique_model: str | None, temperature: float, max_tokens: int, max_cost: float,
    no_adaptive: bool, input_file: str | None, from_stdin: bool, verbose: bool,
):
    """Craft a master-level response."""
    if input_file:
        with open(input_file) as f:
            user_prompt = f.read()
    elif from_stdin or not sys.stdin.isatty():
        user_prompt = sys.stdin.read()
    elif prompt:
        user_prompt = prompt
    else:
        console.print("[red]No prompt provided.[/red]")
        sys.exit(1)

    if not user_prompt.strip():
        console.print("[red]Empty prompt.[/red]")
        sys.exit(1)

    config = CraftConfig.preset(preset)
    config.domain = domain
    config.temperature = temperature
    config.max_tokens = max_tokens
    config.max_cost_usd = max_cost
    if model:
        config.draft_model = model
    if critique_model:
        config.critique_model = critique_model
    if no_adaptive:
        config.adaptive_stop = False

    draft_prov = get_provider(provider, config.draft_model)
    critique_prov = get_provider(provider, config.critique_model or config.draft_model)

    engine = MasterCraftEngine(
        draft_prov.generate,
        critique_provider=critique_prov.generate,
        config=config,
    )

    n_passes = len(config.passes)
    if provider != "mock":
        console.print(
            f"\n[yellow]Cost note:[/yellow] {n_passes} passes, "
            f"~{n_passes}x normal cost. Budget: ${config.max_cost_usd:.2f}\n"
        )

    with console.status("[bold green]Crafting...[/bold green]", spinner="dots"):
        result = asyncio.run(engine.craft(user_prompt))

    if result.adaptive_stop_triggered:
        console.print("[dim]Adaptive stop: critique found no issues, skipped polish.[/dim]\n")

    console.print(Panel(
        result.final_output,
        title=f"[bold]Output[/bold] [dim]({result.total_time_ms:.0f}ms)[/dim]",
        border_style="bright_cyan",
    ))

    _print_cost_report(result, config)

    if verbose and result.draft and result.draft != result.final_output:
        console.print("\n[bold yellow]Draft → Final Diff:[/bold yellow]")
        from difflib import unified_diff
        diff = unified_diff(
            result.draft.splitlines(keepends=True),
            result.final_output.splitlines(keepends=True),
            fromfile="draft", tofile="final",
        )
        diff_text = "".join(diff)
        if diff_text.strip():
            console.print(Panel(diff_text[:2000], title="Draft → Final"))
        else:
            console.print("[dim]No changes between draft and final.[/dim]")

    if verbose and result.critique:
        console.print(Panel(
            result.critique[:1500],
            title="[bold]Critique[/bold]",
            border_style="yellow",
        ))


@main.command()
@click.option("--provider", default="mock", type=click.Choice(["mock", "openai", "anthropic"]))
@click.option("--model", "-m", default=None)
@click.option("--critique-model", default=None)
@click.option("--presets", default="quick,standard,deep", help="Comma-separated presets to test")
@click.option("--domains", default="code", help="Comma-separated domains")
@click.option("--task-limit", type=int, default=None, help="Limit tasks per domain")
@click.option("--output-json", "output_json", is_flag=True, help="Output JSON results")
def eval(
    provider: str, model: str | None, critique_model: str | None,
    presets: str, domains: str, task_limit: int | None, output_json: bool,
):
    """Run evaluation harness against benchmarks.

    Tests baseline vs quick vs standard vs deep across HumanEval (code),
    web component benchmarks, and content quality benchmarks.
    """
    from mastercraft.eval.runner import run_full_eval, summarize_results

    preset_list = [p.strip() for p in presets.split(",")]
    domain_list = [d.strip() for d in domains.split(",")]

    console.print("\n[bold cyan]MasterCraft Eval[/bold cyan]")
    console.print(f"  Provider: {provider}, Model: {model or 'default'}")
    console.print(f"  Presets: {preset_list}, Domains: {domain_list}\n")

    def make_engine_factory(domain: str, preset: str):
        from mastercraft.engine.orchestrator import CraftConfig, MasterCraftEngine
        from mastercraft.providers.base import get_provider

        config = CraftConfig.preset(preset)
        config.domain = domain
        if model:
            config.draft_model = model
        if critique_model:
            config.critique_model = critique_model

        draft_p = get_provider(provider, config.draft_model)
        crit_p = get_provider(provider, config.critique_model or config.draft_model)

        async def engine_call(prompt_text, preset_name):
            engine = MasterCraftEngine(draft_p.generate, crit_p.generate, config)
            return await engine.craft(prompt_text)

        return engine_call

    results = asyncio.run(run_full_eval(
        engine_factory=make_engine_factory,
        presets=preset_list,
        task_limit=task_limit,
    ))

    summary = summarize_results(results)
    console.print(summary)


@main.command()
@click.option("--port", "-p", default=8080)
@click.option("--provider", default="mock", type=click.Choice(["mock", "openai", "anthropic"]))
@click.option("--model", "-m", default=None)
@click.option("--critique-model", default=None)
@click.option("--domain", "-d", default="default")
@click.option("--preset", default="standard")
@click.option("--max-cost", type=float, default=10.0, help="Total budget cap for proxy session")
@click.option("--auth-token", default=None, help="Require this bearer token for requests")
def serve(port: int, provider: str, model: str | None, critique_model: str | None,
          domain: str, preset: str, max_cost: float, auth_token: str | None):
    """Start the MasterCraft proxy server with cost guardrails."""
    from mastercraft.api import run_server

    n_passes = len(CraftConfig.preset(preset).passes)
    console.print(Panel.fit(
        f"[bold green]MasterCraft Proxy[/bold green]\n\n"
        f"  [cyan]http://0.0.0.0:{port}[/cyan]\n"
        f"  Domain: [yellow]{domain}[/yellow]  Preset: [yellow]{preset}[/yellow]\n"
        f"  Cost: [bold yellow]{n_passes}x[/bold yellow] normal (~${max_cost:.2f} budget cap)\n"
        + ("  Auth: [green]token required[/green]\n" if auth_token else "  Auth: [red]none (open endpoint!)[/red]\n") +
        f"\n  Set [bold]OPENAI_BASE_URL=http://localhost:{port}[/bold]",
        border_style="green",
    ))
    run_server(
        port=port, provider=provider, model=model or "",
        critique_model=critique_model or "", domain=domain,
        preset=preset, max_cost=max_cost, auth_token=auth_token,
    )


@main.command()
def domains():
    """List domains and registered plugins."""
    table = Table(title="MasterCraft Domains")
    table.add_column("Domain", style="cyan")
    table.add_column("Type")
    table.add_column("Description")

    builtin = [
        ("default", "built-in", "General expert output"),
        ("web", "built-in", "Frontend + UI: React, CSS, accessibility"),
        ("code", "built-in", "Software engineering + verification"),
        ("content", "built-in", "Writing + editorial quality"),
        ("design", "built-in", "Product design + visual polish"),
        ("architecture", "built-in", "System design + tradeoffs"),
    ]
    for name, typ, desc in builtin:
        table.add_row(name, typ, desc)

    from mastercraft.plugins import list_plugins
    for name in list_plugins():
        table.add_row(name, "plugin", "-")

    console.print(table)


def _print_cost_report(result, config):
    if not result.pass_logs:
        return

    table = Table(title="Cost & Latency Report", box=None)
    table.add_column("Pass", style="cyan")
    table.add_column("Model")
    table.add_column("Tokens", justify="right")
    table.add_column("Latency", justify="right")
    table.add_column("Cost", justify="right")
    table.add_column("Retries", justify="right")

    for log in result.pass_logs:
        status = "[red]ERR[/red]" if log.error else "[green]OK[/green]"
        table.add_row(
            f"{status} {log.name}",
            log.model or "-",
            f"{log.tokens_input}+{log.tokens_output}",
            f"{log.latency_ms:.0f}ms",
            f"${log.cost_usd:.4f}",
            str(log.retries),
        )

    table.add_row(
        "[bold]TOTAL[/bold]", "", str(result.total_tokens),
        f"{result.total_time_ms:.0f}ms",
        f"[bold]${result.total_cost_usd:.4f}[/bold]", "",
    )
    console.print(table)


if __name__ == "__main__":
    main()
