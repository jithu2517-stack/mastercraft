import pytest

from mastercraft.engine import CraftConfig, CraftResult, MasterCraftEngine
from mastercraft.prompts.system import CRITIQUE_PROMPT, DOMAIN_FRAMEWORKS, MASTER_SYSTEM_PROMPTS, POLISH_PROMPT
from mastercraft.providers import MockProvider, get_provider


class TestConfig:
    def test_default(self):
        c = CraftConfig()
        assert c.domain == "default"
        assert "draft" in c.passes
        assert "critique" in c.passes
        assert "polish" in c.passes

    def test_preset_quick(self):
        c = CraftConfig.preset("quick")
        assert len(c.passes) == 1
        assert "draft" in c.passes

    def test_preset_standard(self):
        c = CraftConfig.preset("standard")
        assert len(c.passes) == 3

    def test_preset_deep(self):
        c = CraftConfig.preset("deep")
        assert len(c.passes) == 5


class TestEngine:
    @pytest.mark.asyncio
    async def test_mock_provider_draft(self):
        provider = MockProvider()
        config = CraftConfig()
        config.passes = ["draft"]
        engine = MasterCraftEngine(provider.generate, config)

        result = await engine.craft("Build a simple REST API")
        assert "MOCK" in result.final_output
        assert result.draft
        assert not result.critique
        assert result.total_time_ms >= 0
        assert result.domain == "default"

    @pytest.mark.asyncio
    async def test_full_pipeline_mock(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        engine = MasterCraftEngine(provider.generate, config)

        result = await engine.craft("Build a responsive navbar")
        assert result.final_output
        assert result.draft
        assert result.critique
        assert len(result.pass_results) == 3
        assert result.pass_results[0]["pass"] == "draft"
        assert result.pass_results[1]["pass"] == "critique"
        assert result.pass_results[2]["pass"] == "polish"

    @pytest.mark.asyncio
    async def test_web_domain_context(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        config.domain = "web"
        engine = MasterCraftEngine(provider.generate, config)

        result = await engine.craft("Build a landing page")
        assert result.final_output
        assert result.domain == "web"

    @pytest.mark.asyncio
    async def test_code_domain(self):
        provider = MockProvider()
        config = CraftConfig.preset("quick")
        config.domain = "code"
        engine = MasterCraftEngine(provider.generate, config)

        result = await engine.craft("Write a user authentication module")
        assert result.final_output
        assert result.domain == "code"

    @pytest.mark.asyncio
    async def test_domain_frameworks_exist(self):
        for domain in ["default", "web", "code", "content", "design", "architecture"]:
            assert domain in MASTER_SYSTEM_PROMPTS or domain == "architecture"
            if domain in DOMAIN_FRAMEWORKS:
                frameworks = DOMAIN_FRAMEWORKS[domain]
                assert "checklist" in frameworks
                assert "anti_patterns" in frameworks
                assert len(frameworks["checklist"]) > 0


class TestPrompts:
    def test_all_system_prompts_exist(self):
        expected = ["default", "web", "code", "content", "design", "architecture"]
        for domain in expected:
            assert domain in MASTER_SYSTEM_PROMPTS, f"Missing prompt for {domain}"
            assert len(MASTER_SYSTEM_PROMPTS[domain]) > 100

    def test_critique_prompt_has_output_placeholder(self):
        assert "{output}" in CRITIQUE_PROMPT

    def test_polish_prompt_has_placeholders(self):
        assert "{critique}" in POLISH_PROMPT
        assert "{output}" in POLISH_PROMPT

    def test_web_framework_has_checklist(self):
        web_framework = DOMAIN_FRAMEWORKS["web"]
        assert len(web_framework["checklist"]) >= 10
        assert "Loading states" in " ".join(web_framework["checklist"])

    def test_code_framework_has_anti_patterns(self):
        code_framework = DOMAIN_FRAMEWORKS["code"]
        assert len(code_framework["anti_patterns"]) >= 5
        assert any("God object" in ap for ap in code_framework["anti_patterns"])


class TestProviders:
    def test_get_mock_provider(self):
        provider = get_provider("mock")
        assert isinstance(provider, MockProvider)

    def test_get_openai_provider(self):
        provider = get_provider("openai", model="gpt-4o-mini")
        assert provider.__class__.__name__ == "OpenAIProvider"

    def test_get_anthropic_provider(self):
        provider = get_provider("anthropic", model="claude-3-haiku-20240307")
        assert provider.__class__.__name__ == "AnthropicProvider"

    @pytest.mark.asyncio
    async def test_mock_provider_returns_text(self):
        provider = MockProvider()
        result = await provider.generate("test")
        assert len(result) > 0
        assert "MOCK" in result


class TestCraftResult:
    def test_result_defaults(self):
        result = CraftResult(final_output="test")
        assert result.final_output == "test"
        assert result.draft == ""
        assert result.critique == ""
        assert result.pass_results == []
