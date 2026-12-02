"""Reads the context an Ollama model is loaded with from GET /api/ps. GET only, never changes the server."""
from __future__ import annotations

import httpx

from src.providers.lmstudio import server_root


async def read_context(base_url: str, key: str | None, model_id: str, client: httpx.AsyncClient) -> int | None:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        r = await client.get(server_root(base_url) + "/api/ps", headers=headers)
        body = r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
    items = body.get("models") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return None
    tail = model_id.rsplit("/", 1)[-1]
    for wanted in (model_id, tail):
        for m in items:
            if isinstance(m, dict) and wanted in (m.get("name"), m.get("model")):
                n = m.get("context_length")
                if isinstance(n, int) and not isinstance(n, bool) and n > 0:
                    return n
    return None
