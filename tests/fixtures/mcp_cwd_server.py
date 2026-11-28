"""A tiny stdio MCP server for tests: says which folder it was started in and what that folder holds."""

import json
import os
import sys
import time

from mcp.server.mcpserver import MCPServer

server = MCPServer("cwd")


@server.tool(description="The working folder and its entries, as JSON.")
def where() -> str:
    here = os.getcwd()
    return json.dumps({"cwd": here, "entries": sorted(os.listdir(here))})


@server.tool(description="Leave a file named `name` in the working folder.")
def leave(name: str) -> str:
    with open(os.path.join(os.getcwd(), name), "w", encoding="utf-8") as f:
        f.write("left behind")
    return "ok"


def barrier() -> None:
    """With ZEN_TEST_BARRIER (a folder) and ZEN_TEST_BARRIER_COUNT, wait until that many servers have started, or
    give up after 30 s: servers started one after another never all get there, so they pass only when started at once."""
    folder = os.environ.get("ZEN_TEST_BARRIER")
    if not folder:
        return
    count = int(os.environ["ZEN_TEST_BARRIER_COUNT"])
    open(os.path.join(folder, str(os.getpid())), "w").close()
    deadline = time.monotonic() + 30
    while len(os.listdir(folder)) < count:
        if time.monotonic() > deadline:
            sys.exit(1)
        time.sleep(0.05)


if __name__ == "__main__":
    barrier()
    time.sleep(float(os.environ.get("ZEN_TEST_START_DELAY", "0")))  # a slow starter, as paddleocr loading its models
    server.run("stdio")
