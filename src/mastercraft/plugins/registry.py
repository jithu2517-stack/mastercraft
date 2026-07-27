"""Plugin system for custom domains and checklists.

Users can define their own domains with quality checklists and anti-patterns
without modifying MasterCraft source code.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DomainPlugin:
    name: str
    description: str = ""
    system_prompt: str = ""
    checklist: list[str] = field(default_factory=list)
    anti_patterns: list[str] = field(default_factory=list)
    critique_rubric: str = ""


_registry: dict[str, DomainPlugin] = {}


def register_domain(plugin: DomainPlugin) -> None:
    """Register a custom domain plugin."""
    _registry[plugin.name] = plugin


def unregister_domain(name: str) -> None:
    """Remove a registered domain."""
    _registry.pop(name, None)


def get_plugin(name: str) -> DomainPlugin | None:
    """Get a registered domain plugin by name."""
    return _registry.get(name)


def list_plugins() -> list[str]:
    """List all registered plugin domain names."""
    return list(_registry.keys())


def load_plugin_from_yaml(path: str) -> DomainPlugin:
    """Load a domain plugin from a YAML file."""
    import yaml

    with open(path) as f:
        data = yaml.safe_load(f)

    plugin = DomainPlugin(
        name=data["name"],
        description=data.get("description", ""),
        system_prompt=data.get("system_prompt", ""),
        checklist=data.get("checklist", []),
        anti_patterns=data.get("anti_patterns", []),
        critique_rubric=data.get("critique_rubric", ""),
    )
    register_domain(plugin)
    return plugin


def merge_plugin_into_context(domain: str, context: dict) -> dict:
    """If a plugin is registered for this domain, merge its prompts into the context."""
    plugin = _registry.get(domain)
    if not plugin:
        return context

    if plugin.system_prompt:
        context["system_prompt"] = plugin.system_prompt

    if plugin.checklist:
        context["has_framework"] = True
        existing = context.get("checklist_text", "")
        new_checklist = "\n".join(f"- {item}" for item in plugin.checklist)
        context["checklist_text"] = existing + "\n" + new_checklist if existing else new_checklist

    if plugin.anti_patterns:
        existing = context.get("antipattern_text", "")
        new_anti = "\n".join(f"- {item}" for item in plugin.anti_patterns)
        context["antipattern_text"] = existing + "\n" + new_anti if existing else new_anti

    if plugin.critique_rubric:
        context["critique_rubric"] = plugin.critique_rubric

    return context
