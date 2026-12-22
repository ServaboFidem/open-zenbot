"""Reads the context an Ollama model is loaded with from GET /api/ps. GET only, never changes the server."""
from __future__ import annotations

import httpx

from src.providers.http_failures import HTTP_FAILURES
from src.providers.lmstudio import server_root


def _tagged(name: object) -> object:
    """Ollama's own reading of a model name: one with no tag is `<name>:latest`; an explicit tag stays as it is."""
    if not isinstance(name, str) or not name:
        return name
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


async def read_context(base_url: str, key: str | None, model_id: str, client: httpx.AsyncClient) -> int | None:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        r = await client.get(server_root(base_url) + "/api/ps", headers=headers)
        body = r.json() if r.status_code == 200 else None
    except (*HTTP_FAILURES, ValueError):
        return None
    items = body.get("models") if isinstance(body, dict) else None
    if not isinstance(items, list):
        return None
    tail = model_id.rsplit("/", 1)[-1]
    for wanted in (_tagged(model_id), _tagged(tail)):
        for m in items:
            if isinstance(m, dict) and wanted in (_tagged(m.get("name")), _tagged(m.get("model"))):
                n = m.get("context_length")
                if isinstance(n, int) and not isinstance(n, bool) and n > 0:
                    return n
    return None
