"""OpenAI-compatible proxy with cost guardrails and optional auth.

Drop-in: point OPENAI_BASE_URL here for augmented responses with cost caps.
"""


from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from mastercraft.engine.orchestrator import CraftConfig, MasterCraftEngine
from mastercraft.guardrails.cost import BudgetTracker
from mastercraft.providers.base import get_provider

app = FastAPI(title="MasterCraft Proxy", version="0.2.0")

_tracker = BudgetTracker()
_engine_config: dict = {}
_auth_token: str | None = None


def _check_auth(request: Request) -> None:
    if _auth_token is None:
        return
    auth = request.headers.get("Authorization", "")
    expected = f"Bearer {_auth_token}"
    if auth != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing auth token")


def _build_engine():
    config = CraftConfig.preset(_engine_config.get("preset", "standard"))
    config.domain = _engine_config.get("domain", "default")
    if _engine_config.get("model"):
        config.draft_model = _engine_config["model"]
    if _engine_config.get("critique_model"):
        config.critique_model = _engine_config["critique_model"]
    if _engine_config.get("max_cost"):
        config.max_cost_usd = _engine_config["max_cost"]

    draft_p = get_provider(_engine_config.get("provider", "mock"), config.draft_model)
    crit_p = get_provider(
        _engine_config.get("provider", "mock"),
        config.critique_model or config.draft_model,
    )
    return MasterCraftEngine(draft_p.generate, crit_p.generate, config), config


@app.post("/v1/chat/completions")
@app.post("/chat/completions")
async def chat_completions(request: Request):
    _check_auth(request)

    body = await request.json()
    messages = body.get("messages", [])
    user_content = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_content = m.get("content", "")
            break

    engine, config = _build_engine()

    estimated = _tracker.estimate_cost(config.draft_model, len(user_content) // 4)
    allowed, reason = _tracker.check_allow(estimated * len(config.passes))
    if not allowed:
        raise HTTPException(status_code=402, detail=reason)

    result = await engine.craft(user_content)
    _tracker.record_cost(result.total_cost_usd, config.draft_model, result.total_tokens)

    return JSONResponse(content={
        "id": "mastercraft",
        "object": "chat.completion",
        "created": 0,
        "model": "mastercraft",
        "choices": [{
            "index": 0,
            "message": {"role": "assistant", "content": result.final_output},
            "finish_reason": "stop",
        }],
        "usage": {
            "prompt_tokens": sum(plog.tokens_input for plog in result.pass_logs),
            "completion_tokens": sum(plog.tokens_output for plog in result.pass_logs),
            "total_tokens": result.total_tokens,
        },
        "mastercraft_meta": {
            "total_cost_usd": result.total_cost_usd,
            "total_time_ms": result.total_time_ms,
            "passes": [p.name for p in result.pass_logs],
            "adaptive_stop": result.adaptive_stop_triggered,
            "budget_remaining": _tracker.max_total_usd - _tracker.total_spent,
        },
    })


@app.post("/craft")
async def craft_endpoint(request: Request):
    _check_auth(request)
    body = await request.json()
    prompt = body.get("prompt", "")

    engine, config = _build_engine()
    config.domain = body.get("domain", config.domain)

    result = await engine.craft(prompt)
    return JSONResponse(content={
        "final_output": result.final_output,
        "draft": result.draft if body.get("include_draft") else "",
        "critique": result.critique if body.get("include_critique") else "",
        "pass_logs": [
            {"name": plog.name, "tokens": plog.tokens_input + plog.tokens_output,
             "cost_usd": plog.cost_usd, "latency_ms": plog.latency_ms}
            for plog in result.pass_logs
        ],
        "total_cost_usd": result.total_cost_usd,
        "total_time_ms": result.total_time_ms,
        "adaptive_stop_triggered": result.adaptive_stop_triggered,
    })


@app.get("/budget")
async def budget_status(request: Request):
    _check_auth(request)
    return JSONResponse(content={
        "total_spent": _tracker.total_spent,
        "max_total": _tracker.max_total_usd,
        "max_per_request": _tracker.max_per_request_usd,
        "remaining": _tracker.max_total_usd - _tracker.total_spent,
        "requests": len(_tracker.cost_history),
    })


@app.get("/health")
async def health():
    return {"status": "ok"}


def run_server(
    port: int = 8080, provider: str = "mock", model: str = "",
    critique_model: str = "", domain: str = "default", preset: str = "standard",
    max_cost: float = 10.0, auth_token: str | None = None,
):
    global _auth_token
    _auth_token = auth_token

    _engine_config["provider"] = provider
    _engine_config["model"] = model
    _engine_config["critique_model"] = critique_model
    _engine_config["domain"] = domain
    _engine_config["preset"] = preset
    _engine_config["max_cost"] = max_cost

    _tracker.max_total_usd = max_cost

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
