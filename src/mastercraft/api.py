"""OpenAI-compatible proxy server for MasterCraft.

Drop-in: point OPENAI_BASE_URL here and every request gets the 3-pass treatment.
"""

import json
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

from mastercraft.engine import CraftConfig, MasterCraftEngine
from mastercraft.providers import get_provider

app = FastAPI(
    title="MasterCraft Proxy",
    description="Elevate LLM output to master-craftsman level",
    version="0.1.0",
)

_engine_config: dict = {
    "domain": "default",
    "preset": "standard",
    "provider": "mock",
    "model": "",
}
_upstream_url: str = "https://api.openai.com"
_upstream_key: str = ""


def _build_engine():
    prov = get_provider(_engine_config["provider"], _engine_config.get("model") or None)
    config = CraftConfig.preset(_engine_config["preset"])
    config.domain = _engine_config["domain"]
    return MasterCraftEngine(prov.generate, config)


@app.post("/v1/chat/completions")
@app.post("/chat/completions")
async def chat_completions(request: Request):
    body = await request.json()
    messages = body.get("messages", [])
    user_content = ""
    for m in reversed(messages):
        if m.get("role") == "user":
            user_content = m.get("content", "")
            break

    engine = _build_engine()
    import asyncio
    result = await engine.craft(user_content)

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
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    })


@app.post("/craft")
async def craft_endpoint(request: Request):
    body = await request.json()
    prompt = body.get("prompt", "")
    domain = body.get("domain", _engine_config["domain"])
    preset = body.get("preset", _engine_config["preset"])

    prov = get_provider(_engine_config["provider"], _engine_config.get("model") or None)
    config = CraftConfig.preset(preset)
    config.domain = domain
    engine = MasterCraftEngine(prov.generate, config)

    import asyncio
    result = await engine.craft(prompt)

    return JSONResponse(content={
        "final_output": result.final_output,
        "draft": result.draft,
        "critique": result.critique,
        "passes": [p["pass"] for p in result.pass_results],
        "total_time_ms": result.total_time_ms,
        "domain": domain,
    })


@app.get("/health")
async def health():
    return {"status": "ok"}


def run_server(port: int = 8080, provider: str = "mock", model: str = "", domain: str = "default", preset: str = "standard"):
    _engine_config["provider"] = provider
    _engine_config["model"] = model
    _engine_config["domain"] = domain
    _engine_config["preset"] = preset

    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
