"""The context a local server has a model loaded with: LM Studio, then llama.cpp, then Ollama. GET only."""
from __future__ import annotations

import httpx

from src.providers import llamacpp, lmstudio, ollama
from src.providers.lmstudio import server_root  # noqa: F401  (shared by all three readers)


async def loaded_context(base_url: str, key: str | None, model_id: str, client: httpx.AsyncClient) -> int | None:
    """The first positive loaded context any of the three servers reports; never raises."""
    try:
        models = await lmstudio.read_models(base_url, key, client)
        found = lmstudio.find(models, model_id) if models else None
        if found and found.loaded_context and found.loaded_context > 0:
            return found.loaded_context
        return await llamacpp.read_n_ctx(base_url, key, client) or await ollama.read_context(base_url, key, model_id, client)
    except Exception:
        return None
