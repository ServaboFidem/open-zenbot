"""Entry point. `python -m src.harness.main` starts the harness with every
bot under bot-prompts/ and every skill under the skills directory."""

from __future__ import annotations

import copy
import logging
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

from dotenv import dotenv_values

from src.memory.ledger import Ledger
from src.providers import registry
from src.providers.secrets import SecretNotFound
from src.providers.store import ProviderStoreError
from src.skills.catalog import Catalog
from src.skills.loader import load_dir

from . import auth as api_auth
from .api import Harness, create_app
from .bot import Bot
from .bot_prompts import load_dir as load_bot_prompts
from .config import HarnessConfig
from .model_retire import ModelRetirer
from .model_roles import ModelRoles

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"  # the repo's .env, wherever the harness is started from


def env_file(env: Mapping[str, str] = os.environ) -> Path:
    """ZEN_ENV_FILE when set and non-empty (the installed app keeps its .env outside the repo), else the repo's."""
    moved = env.get("ZEN_ENV_FILE")
    return Path(moved) if moved else ENV_FILE


def load_env_file(path: Path) -> list[str]:
    """Copy the file's settings into the environment, never over one already set (the shell wins).
    Returns the names it set; never the values, which are keys."""
    loaded = []
    for name, value in dotenv_values(path).items():
        if value is not None and name not in os.environ:
            os.environ[name] = value
            loaded.append(name)
    return loaded


def build_harness(config: HarnessConfig | None = None) -> Harness:
    config = config or HarnessConfig()
    config.validate()
    import src.decider.adapters.decision_model  # noqa: F401 - registers the scorer
    import src.decider.adapters.letter_model  # noqa: F401 - registers the local scorer
    import src.decider.adapters.systemone  # noqa: F401 - registers the typed local scorer
    import src.providers.openrouter  # noqa: F401 - registers the provider
    from src.decider import registry as scorers

    # a scorer on another provider needs that provider's address: it is chosen in Settings (harness.json)
    from_env = "openrouter" in scorers.provider_kinds(config.scorer_kind)
    if not from_env:  # said whether or not a key is in the environment: a saved key binds chat without it too
        print(f"ZEN_SCORER={config.scorer_kind} is not set up from the environment: choose it on Settings > Models > Jobs",
              file=sys.stderr)
    try:
        provider = registry.get(config.provider_kind, key_ref=config.key_ref, model=config.model)
        scorer = scorers.get(config.scorer_kind, key_ref=config.key_ref, model=config.decision_model) if from_env else None
    except SecretNotFound:  # no key in the environment: start unbound, the GUI's Settings page binds one
        provider, scorer = None, None
    ledger = Ledger(config.vault_root)
    catalog = Catalog()
    # the catalog keeps the first skill of a slug (or name), so the user's folder goes first and wins; its
    # discovered/ (SkillTuner's) is left to the watcher, below, so a discovered skill never shadows another
    from src.vault_settings import user_skills_dir

    folders = [user_skills_dir(config.vault_root), config.skills_dir]
    # made now, so the files server is handed it read-only from the start (a folder made later would reach it
    # only after a restart): a skill recorded or approved this run must be readable at once
    folders[0].mkdir(parents=True, exist_ok=True)
    for folder in folders:
        for r in load_dir(folder, skill_config(config), skip={"discovered"} if folder == folders[0] else frozenset()):
            if r.ok:
                catalog.add_skill(r.skill)
    h = Harness(config=config, provider=provider, ledger=ledger, catalog=catalog, scorer=scorer)
    # discovered skills load last, under the watcher's rules (links refused, a taken slug or name dropped and
    # logged), and before the bots are made, so a bot file naming one still has it at start
    if h.skill_watcher is not None:
        h.skill_watcher.scan()
    saved = ModelRoles.load(config.vault_root)  # Settings > Models > Jobs, once saved, wins over the environment
    if saved is not None:
        try:
            h.apply_models(saved)
        except ProviderStoreError as e:
            print(f"vault-settings/harness.json not applied: {e}", file=sys.stderr)
    else:  # nothing saved and no key in the environment: a key saved on a provider (providers.json) still binds
        h.bind_saved_key()
    prompts = _bot_prompts(config, ledger)
    for p in prompts:
        bot = Bot(p.name, p.role, p.instructions, id=p.id, mcps=list(p.mcps or []), studio=p.studio, places=list(p.places), closed=p.closed, narrates=p.narrates, tunes_skills=p.tunes_skills, tunes_prompts=p.tunes_prompts, always_skills=list(p.always_skills))
        wanted = catalog.skills() if p.skills is None else [s for s in (catalog.skill(ref) for ref in p.skills) if s is not None]
        for s in wanted:
            bot.attach_skill(s, config.max_skills_per_bot)
        h.add_bot(bot)
    # Apply the Obsidian activation gate after saved bots load so a saved librarian.md stays hidden while Obsidian is off
    if h.obsidian is not None:
        h._sync_obsidian(h.obsidian.active)
    # saved choices leave the models this release lists as retired, once the bots exist and before any task runs
    try:
        h.retirer = ModelRetirer(h)
        h.retirer.apply_shipped()
    except Exception as e:  # never stop a start over it: the live check tries again
        print(f"models: the retirement pass failed ({type(e).__name__})", file=sys.stderr)
    return h


def _bot_prompts(config: HarnessConfig, ledger: Ledger) -> list:
    """Bring <vault>-bots/ up to date from the shipped folder, then load bots from <vault>-bots/ only. A shipped bot
    whose copy could not be written or read stands in for this run, and so does one whose release changed what the bot
    may do but could not be merged into the copy."""
    from src.memory.ledger import Kind

    from .bot_sync import sync

    installed = config.bots_write_dir
    try:
        report = sync(config.bot_prompts_dir, installed)
    except Exception as e:  # never stop a start over the sync: load what is there
        print(f"bots: the sync from {config.bot_prompts_dir} failed ({type(e).__name__}); loading {installed} as it is",
              file=sys.stderr)
        report = None
    standing_in = {p.id for p in report.fallback} if report is not None else set()
    if report is not None and report.changed():
        try:
            ledger.append(Kind.bots, "", "", event="sync", **report.counts())
        except Exception as e:  # the bots are synced already: a ledger that cannot be written does not stop the start
            print(f"bots: the sync could not be written to the ledger ({type(e).__name__})", file=sys.stderr)
        if report.source_missing:
            print(f"bots: no shipped bots in {config.bot_prompts_dir}; loading {installed} as it is", file=sys.stderr)
        for bot_id in report.clashed:
            print(f"bots: {bot_id}: kept your text where the release changed the same lines", file=sys.stderr)
        for bot_id in report.invalid:
            print(f"bots: {bot_id}: the release could not be merged into your copy; it was left as it is"
                  + ("; the release changes what the bot may do, so the shipped bot is used until then"
                     if bot_id in standing_in else ""), file=sys.stderr)
        for bot_id in report.failed:
            print(f"bots: {bot_id}: could not be read or written", file=sys.stderr)
        for bot_id in report.skipped:
            print(f"bots: {bot_id}: a new shipped bot has the id of one of yours; yours was kept", file=sys.stderr)
    found, errors = load_bot_prompts(installed, report=True)
    for err in errors:
        print(f"{installed.name}: skipped {err}", file=sys.stderr)
    by_id = {p.id: p for p in found}
    for p in report.fallback if report is not None else []:
        by_id[p.id] = p  # over the copy: it is missing, unreadable, or lacks rules the release added
    return list(by_id.values())


def skill_config(config: HarnessConfig):
    from src.skills.loader import SkillConfig

    return SkillConfig(config.max_skill_bytes, config.max_skills_per_bot)


TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")


def read_token(stream: TextIO, limit: int = 200) -> str:
    """One line from the stream, stripped. The refusal never echoes the line: it may be a secret."""
    try:
        token = stream.readline().lstrip("\ufeff").strip()  # some Windows pipes start with a BOM
    except (AttributeError, ValueError, OSError):  # no stdin, a closed one, or bytes that are not text
        raise SystemExit("--token-stdin: standard input could not be read as text.") from None
    if not token:
        raise SystemExit("--token-stdin: no token on standard input.")
    if len(token) > limit or not TOKEN_RE.fullmatch(token):
        raise SystemExit(f"--token-stdin: the token must be at most {limit} URL-safe characters (A-Z a-z 0-9 _ -).")
    return token


def choose_token(argv: list[str], stdin: TextIO) -> tuple[str, bool]:
    """(token, made_here): the one handed over on stdin, else a fresh one."""
    if "--token-stdin" in argv:
        return read_token(stdin), False
    return api_auth.new_token(), True


GUI_ADDRESS = "http://127.0.0.1:8080"  # where `npm run serve` shows the workspace


def sign_in_line(token: str) -> str:
    return f"Developer sign-in: {GUI_ADDRESS}/#token={token}"


class QueryFreeAccess(logging.Filter):
    """Keeps a request's query (a signature) out of uvicorn's access log."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3 and isinstance(args[2], str):
            record.args = (*args[:2], args[2].split("?", 1)[0], *args[3:])
        return True


def log_config() -> dict:
    """uvicorn's own logging config with the access logger's filter added (one added after start is dropped)."""
    from uvicorn.config import LOGGING_CONFIG

    cfg = copy.deepcopy(LOGGING_CONFIG)
    cfg.setdefault("filters", {})["query_free"] = {"()": QueryFreeAccess}
    cfg["loggers"]["uvicorn.access"]["filters"] = ["query_free"]
    return cfg


READY_PREFIX = "openzenbot-ready "


def ready_line(token: str, port: int) -> str:
    """Printed on stdout once the server is listening: the app that started this harness sends its token only after
    it has read this line from the child it spawned (a stray holding the port would have made our bind fail). The
    proof needs the token, so nothing this harness starts (an MCP server writing to the inherited stderr, a probe) can
    print it; it reveals nothing of the token."""
    return READY_PREFIX + api_auth.ready_proof(token, port)


def make_server(config, on_started):
    """A uvicorn server that calls on_started once its socket is bound (startup ran to the end): uvicorn runs the
    lifespan first and binds after it, and exits when the bind fails."""
    import uvicorn

    class ReadyServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                on_started()

    return ReadyServer(config)


def serve(app, host: str, port: int, on_started) -> None:
    """uvicorn.run, with on_started called once the server is listening."""
    import uvicorn

    server = make_server(uvicorn.Config(app, host=host, port=port, log_level="info", log_config=log_config()), on_started)
    try:
        server.run()
    except KeyboardInterrupt:  # uvicorn re-raises a captured Ctrl+C after shutting down; uvicorn.run swallows it too
        pass
    if not server.started:
        raise SystemExit(3)  # uvicorn.run's own exit code for a server that did not start


def main(argv: list[str] | None = None) -> int:
    token, made_here = choose_token(sys.argv[1:] if argv is None else argv, sys.stdin)

    from .telemetry import DSN_ENV, init_tracing

    # first: the settings below, the provider key, and the MCP servers' ${VAR}s all read the environment
    env_path = env_file()
    loaded = load_env_file(env_path)
    if loaded:
        print(f"{env_path.name}: {len(loaded)} {'setting' if len(loaded) == 1 else 'settings'} ({', '.join(sorted(loaded))})", file=sys.stderr)
    from src.providers import tracing as llm_tracing
    from src.vault_settings import migrate, settings_dir

    from . import tracing_settings

    # settings live beside the vault, out of the files MCP server's reach: move an older <vault>/settings/ out first
    vault_root = HarnessConfig().vault_root
    for note in migrate(vault_root):
        print(f"{settings_dir(vault_root).name}: {note}", file=sys.stderr)
    # Settings > Tracing, once saved, wins over .env
    eff = tracing_settings.effective(vault_root)
    if init_tracing(dsn=eff["sentry"]["dsn"]):
        print(f"sentry tracing on ({DSN_ENV if eff['sentry']['source'] == '.env' else settings_dir(vault_root).name + '/tracing.json'})", file=sys.stderr)
    if llm_tracing.init_langfuse(tracing_settings.langfuse_env(eff["langfuse"])):
        print(f"langfuse tracing on ({eff['langfuse']['base_url'] or 'cloud'}, from {eff['langfuse']['source']})", file=sys.stderr)
    print(f"vault: {Path(vault_root).expanduser()}", file=sys.stderr)
    h = build_harness(HarnessConfig(api_token=token))
    if not h.bots:
        print(f"no bots: add a file under {h.config.bots_write_dir}/ (name, role in frontmatter; instructions in the body) or create one in the app", file=sys.stderr)
    if not h.bound:
        print("no usable key in the environment or on a saved provider: the harness is unbound until Settings binds a provider (or set OPENROUTER_API_KEY / ZEN_KEY_REF)", file=sys.stderr)
    print(f"zen-agents harness on http://{h.config.host}:{h.config.port}  provider={h.provider.kind}  scorer={h.scorer.kind if h.scorer else None}  "
          f"bots={len(h.bots)}  skills={len(h.catalog.skills())}  ledger={h.ledger.file}")
    if made_here:
        print(sign_in_line(token), file=sys.stderr)
    try:
        port = h.config.port
        serve(create_app(h), h.config.host, port, lambda: print(ready_line(token, port), flush=True))
    finally:
        llm_tracing.shutdown()  # send what is buffered
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
