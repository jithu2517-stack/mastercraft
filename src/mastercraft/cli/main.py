from __future__ import annotations

import asyncio
import sys

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from mastercraft.engine import CraftConfig, MasterCraftEngine
from mastercraft.providers import get_provider

console = Console()


@click.group()
def main():
    """MasterCraft — Elevate any AI output to master-craftsman level.

    Wraps your prompts with expert deliberation, self-critique,
    and iterative refinement. Works with any LLM.
    """


@main.command()
@click.argument("prompt", required=False)
@click.option("--domain", "-d", default="default",
              type=click.Choice(["default", "web", "code", "content", "design", "architecture"]))
@click.option("--preset", "-p", default="standard",
              type=click.Choice(["quick", "standard", "deep"]))
@click.option("--provider", default="mock",
              type=click.Choice(["mock", "openai", "anthropic"]))
@click.option("--model", "-m", default=None, help="Model name")
@click.option("--temperature", "-t", type=float, default=0.3)
@click.option("--max-tokens", type=int, default=4096)
@click.option("--file", "-f", "input_file", type=click.Path(exists=True))
@click.option("--stdin", "from_stdin", is_flag=True)
def craft(
    prompt: str | None,
    domain: str,
    preset: str,
    provider: str,
    model: str | None,
    temperature: float,
    max_tokens: int,
    input_file: str | None,
    from_stdin: bool,
):
    """Craft a master-level response from any prompt."""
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

    prov = get_provider(provider, model)
    config = CraftConfig.preset(preset)
    config.domain = domain
    config.temperature = temperature
    config.max_tokens = max_tokens

    engine = MasterCraftEngine(prov.generate, config)

    console.print(f"\n[bold cyan]MasterCraft[/bold cyan] [dim]domain={domain} preset={preset} passes={config.passes}[/dim]\n")

    async def run():
        return await engine.craft(user_prompt)

    with console.status("[bold green]Crafting...[/bold green]", spinner="dots"):
        result = asyncio.run(run())

    console.print(Panel(
        result.final_output,
        title=f"[bold]Final Output[/bold] [dim]({result.total_time_ms:.0f}ms)[/dim]",
        border_style="bright_cyan",
    ))

    table = Table(show_header=False, box=None)
    table.add_column(style="dim")
    table.add_column()
    table.add_row("Domain", domain)
    table.add_row("Model", result.model_used)
    table.add_row("Passes", ", ".join(config.passes))
    table.add_row("Total time", f"{result.total_time_ms:.0f}ms")
    console.print(table)


@main.command()
@click.option("--port", "-p", default=8080, help="Port to listen on")
@click.option("--provider", default="mock", type=click.Choice(["mock", "openai", "anthropic"]))
@click.option("--model", "-m", default=None)
@click.option("--domain", "-d", default="default",
              type=click.Choice(["default", "web", "code", "content", "design", "architecture"]))
@click.option("--preset", default="standard", type=click.Choice(["quick", "standard", "deep"]))
def serve(port: int, provider: str, model: str | None, domain: str, preset: str):
    """Start MasterCraft proxy server (OpenAI-compatible endpoint)."""
    from mastercraft.api import run_server

    console.print(Panel.fit(
        f"[bold green]MasterCraft Server[/bold green]\n\n"
        f"Listening on [cyan]http://0.0.0.0:{port}[/cyan]\n"
        f"Domain: [yellow]{domain}[/yellow] | Preset: [yellow]{preset}[/yellow]\n\n"
        f"Set [bold]OPENAI_BASE_URL=http://localhost:{port}[/bold] in your app\n"
        f"or POST to [bold]/v1/chat/completions[/bold] or [bold]/craft[/bold]",
        border_style="green",
    ))
    run_server(
        port=port,
        provider=provider,
        model=model or "",
        domain=domain,
        preset=preset,
    )


@main.command()
def domains():
    """Show available domains and what they specialize in."""
    table = Table(title="MasterCraft Domains")
    table.add_column("Domain", style="cyan")
    table.add_column("Specialization")
    table.add_column("Checklist Items")

    domains = [
        ("default", "General expert-level output", "Core quality standards"),
        ("web", "Frontend, React, CSS, UX, accessibility", "15 point web quality checklist"),
        ("code", "Software engineering, architecture, APIs", "15 point code quality checklist"),
        ("content", "Writing, strategy, editorial", "10 point content quality checklist"),
        ("design", "UI/UX design, design systems, branding", "Visual polish standards"),
        ("architecture", "System design, distributed systems, scaling", "Architecture decision framework"),
    ]

    for name, spec, checklist in domains:
        table.add_row(name, spec, checklist)

    console.print(table)


if __name__ == "__main__":
    main()
