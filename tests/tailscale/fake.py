"""A stand-in for TailscaleCli answering the recorded fixtures. No program runs."""

import json
from pathlib import Path

from src.tailscale.cli import TailscaleError

FX = Path(__file__).parent / "fixtures"


def fx(name):
    return json.loads((FX / name).read_text(encoding="utf-8"))


class FakeCli:
    def __init__(self, status="status_running.json", serve="serve_empty.json", fail=None):
        self.status_fx = status
        self.serve_fx = serve
        self.fail = fail  # an exception the next status() raises, once
        self.serve_error = None  # a TailscaleError kind serve_on/serve_off raise
        self.calls = []

    def status(self):
        self.calls.append("status")
        if self.fail is not None:
            e, self.fail = self.fail, None
            raise e
        return fx(self.status_fx)

    def serve_status(self):
        self.calls.append("serve_status")
        return fx(self.serve_fx)

    def serve_on(self, local_port, https_port):
        self.calls.append(("serve_on", local_port, https_port))
        if self.serve_error:
            raise TailscaleError(self.serve_error)
        self.serve_fx = "serve_ours.json" if https_port == 443 else f"serve_ours_{https_port}.json"

    def serve_off(self, https_port):
        self.calls.append(("serve_off", https_port))
        if self.serve_error:
            raise TailscaleError(self.serve_error)
        self.serve_fx = "serve_empty.json"
