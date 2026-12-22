"""Reads a llama.cpp server's context per slot from GET /props. GET only, never changes the server."""
from __future__ import annotations

import httpx

from src.providers.http_failures import HTTP_FAILURES
from src.providers.lmstudio import server_root


async def read_n_ctx(base_url: str, key: str | None, client: httpx.AsyncClient) -> int | None:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    try:
        r = await client.get(server_root(base_url) + "/props", headers=headers)
        body = r.json() if r.status_code == 200 else None
    except (*HTTP_FAILURES, ValueError):
        return None
    settings = body.get("default_generation_settings") if isinstance(body, dict) else None
    n = settings.get("n_ctx") if isinstance(settings, dict) else None
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else None
