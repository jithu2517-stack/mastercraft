import pytest

from mastercraft.engine.orchestrator import CraftConfig, CraftResult, MasterCraftEngine, PassLog
from mastercraft.guardrails.cost import BudgetTracker
from mastercraft.plugins.registry import DomainPlugin, get_plugin, list_plugins, register_domain
from mastercraft.providers.base import LLMResponse, MockProvider, get_provider
from mastercraft.sandbox.executor import SandboxResult, verify_code


class TestConfig:
    def test_default(self):
        c = CraftConfig()
        assert c.domain == "default"
        assert len(c.passes) == 3
        assert c.adaptive_stop is True
        assert c.max_cost_usd == 5.0

    def test_presets(self):
        assert len(CraftConfig.preset("baseline").passes) == 1
        assert len(CraftConfig.preset("quick").passes) == 1
        assert len(CraftConfig.preset("standard").passes) == 3
        assert len(CraftConfig.preset("deep").passes) == 5

    def test_validation_rejects_bad_domain(self):
        with pytest.raises(ValueError):
            CraftConfig(domain="invalid_domain")

    def test_validation_accepts_valid_domains(self):
        for d in ["default", "web", "code", "content", "design", "architecture"]:
            c = CraftConfig(domain=d)
            assert c.domain == d


class TestEngine:
    @pytest.mark.asyncio
    async def test_baseline_draft(self):
        provider = MockProvider()
        config = CraftConfig(passes=["draft"])
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Write a hello world function")
        assert "MOCK" in result.final_output
        assert len(result.pass_logs) == 1
        assert result.pass_logs[0].name == "draft"

    @pytest.mark.asyncio
    async def test_standard_pipeline(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Build a REST API")
        assert result.final_output
        assert result.draft
        assert result.critique
        assert len(result.pass_logs) == 3
        assert result.total_time_ms > 0

    @pytest.mark.asyncio
    async def test_adaptive_stop_on_empty_critique(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Say hello")
        assert result.final_output
        assert result.critique

    @pytest.mark.asyncio
    async def test_cost_tracking(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Test")
        assert result.total_cost_usd >= 0
        assert result.total_tokens > 0
        assert len(result.pass_logs) > 0
        for log in result.pass_logs:
            assert hasattr(log, "cost_usd")

    @pytest.mark.asyncio
    async def test_web_domain(self):
        provider = MockProvider()
        config = CraftConfig.preset("standard")
        config.domain = "web"
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Build a navbar")
        assert result.domain == "web"
        assert result.final_output

    @pytest.mark.asyncio
    async def test_code_domain(self):
        provider = MockProvider()
        config = CraftConfig.preset("quick")
        config.domain = "code"
        engine = MasterCraftEngine(provider.generate, config=config)
        result = await engine.craft("Write a sort function")
        assert result.domain == "code"


class TestSandbox:
    def test_valid_code_passes(self):
        code = "def add(a, b):\n    return a + b"
        test = "assert add(2, 3) == 5\nassert add(0, 0) == 0"
        result = verify_code(code, test, run_lint=False, run_typecheck=False)
        assert result.passed
        assert "passed" in result.test_output

    def test_failing_code(self):
        code = "def add(a, b):\n    return a - b"
        test = "assert add(2, 3) == 5"
        result = verify_code(code, test, run_lint=False, run_typecheck=False)
        assert not result.passed

    def test_syntax_error(self):
        code = "def add(a, b)\n    return a + b"
        test = "assert add(2, 3) == 5"
        result = verify_code(code, test, run_lint=False, run_typecheck=False)
        assert not result.passed

    def test_result_dataclass(self):
        r = SandboxResult(passed=True, test_output="ok", lint_output="clean", typecheck_output="clean")
        assert r.passed
        assert "ok" in r.test_output


class TestGuardrails:
    def test_budget_tracker_estimates(self):
        bt = BudgetTracker(max_total_usd=10.0, max_per_request_usd=2.0)
        est = bt.estimate_cost("gpt-4o", 10000, 5000)
        assert est > 0

    def test_budget_allows(self):
        bt = BudgetTracker(max_total_usd=10.0, max_per_request_usd=2.0)
        ok, _ = bt.check_allow(0.01)
        assert ok

    def test_budget_denies_exceeded(self):
        bt = BudgetTracker(max_total_usd=1.0, max_per_request_usd=2.0)
        ok, reason = bt.check_allow(5.0)
        assert not ok
        assert "per-request cap" in reason.lower()

    def test_total_budget_tracks_correctly(self):
        bt = BudgetTracker(max_total_usd=10.0)
        bt.record_cost(3.0, "gpt-4o", 10000)
        bt.record_cost(4.0, "gpt-4o", 10000)
        assert bt.total_spent == 7.0


class TestPlugins:
    def test_register_and_get(self):
        plugin = DomainPlugin(name="test-domain", description="A test", checklist=["item1", "item2"])
        register_domain(plugin)
        retrieved = get_plugin("test-domain")
        assert retrieved is not None
        assert retrieved.name == "test-domain"
        assert len(retrieved.checklist) == 2
        assert "test-domain" in list_plugins()

    def test_unregister(self):
        from mastercraft.plugins.registry import unregister_domain
        plugin = DomainPlugin(name="temp", description="x")
        register_domain(plugin)
        assert get_plugin("temp") is not None
        unregister_domain("temp")
        assert get_plugin("temp") is None


class TestProviders:
    def test_mock_provider(self):
        p = get_provider("mock")
        assert isinstance(p, MockProvider)

    @pytest.mark.asyncio
    async def test_mock_response(self):
        p = MockProvider()
        resp = await p.generate("test", system="be helpful")
        assert isinstance(resp, LLMResponse)
        assert "MOCK" in resp.text
        assert resp.tokens_input > 0
        assert resp.tokens_output > 0

    def test_openai_provider_creates(self):
        p = get_provider("openai")
        assert p.__class__.__name__ == "OpenAIProvider"

    def test_anthropic_provider_creates(self):
        p = get_provider("anthropic")
        assert p.__class__.__name__ == "AnthropicProvider"


class TestPassLog:
    def test_pass_log_defaults(self):
        log = PassLog(name="draft", model="gpt-4o")
        assert log.tokens_input == 0
        assert log.error is None


class TestCraftResult:
    def test_defaults(self):
        r = CraftResult()
        assert r.final_output == ""
        assert r.total_cost_usd == 0.0
        assert r.adaptive_stop_triggered is False
