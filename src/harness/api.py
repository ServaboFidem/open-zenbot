"""Local HTTP API. The GUI boundary.

Loopback only. Never returns a key value: the provider is the only object
that holds one, and nothing serializes the provider.
"""

from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, suppress
import hashlib
import json
import logging
import re
import secrets
import shutil
import threading
import time
from collections import Counter, OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Literal, NamedTuple
from urllib.parse import urlsplit

import yaml
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi import Request
from uuid import uuid4
from pydantic import BaseModel, Field

from src.decider.fit import FitConfig, FitEngine
from src.decider.interface import BandConfig, ConfirmState, Scorer
from src.decider.router import CatalogRouter, RouterConfig
from src.memory.dream import DreamMarks, Dreamer, Interrupted
from src.prompttuner.routes import prompttuner_router
from src.prompttuner.store import PromptSuggestionStore, PromptTunerState
from src.prompttuner.tuner import PromptTuner
from src.skilltuner.casemark import CaseMark, new_client as casemark_client
from src.skilltuner.github import GitHub, new_client as github_client
from src.skilltuner.github_source import GitHubSkills
from src.skilltuner.repos import RepoEntry, RepoStore
from src.skilltuner.settings import TunerState
from src.skilltuner.suggestions import SuggestionStore
from src.skilltuner.routes import skilltuner_router
from src.skilltuner.tuner import SkillTuner
from src.skilltuner.watcher import SkillWatcher
from src.memory.exclusion import ExclusionError, exclusion
from src.memory.graph import SHARED, MemoryGraph, SessionCache, Tier, make_store
from src.memory.import_dir import DirImporter, ScanStore, scan_dir
from src.memory.ingest import CompositeConverter, Ingestor, MarkdownifyConverter, MarkitdownConverter, PlainConverter
from src.memory.learn import Learner
from src.memory.ledger import Kind, Ledger, ledger_path_for
from src.memory.recall import MemoryRecall, RecallConfig
from src.memory.search_tool import register_memory_search
from src.memory.warmup import Warmup
import os

from src.harness import auth as api_auth  # the module, so a test can swap new_token
from src.harness.phone_routes import phones_router
from src.harness.hosts import HostCheck
from src.harness.phones import Pairing, PhoneStore
from src.tailscale.cli import TailscaleCli
from src.tailscale.routes import tailscale_router
from src.tailscale.service import TailscaleService
from src.tailscale.settings import FILE as SERVE_PORT_FILE
from src.tailscale.settings import ServePort
from src.tailscale.state import State as TailscaleState

import src.decider.adapters.decision_model  # noqa: F401 - registers the built-in scorer kind
import src.decider.adapters.letter_model  # noqa: F401 - registers the local scorer kind
import src.decider.adapters.systemone  # noqa: F401 - registers the typed local scorer kind
import src.providers.openrouter  # noqa: F401 - registers the built-in provider kind
from src.providers import registry as providers
from src.decider import registry as scorers
from src.providers.interface import Provider, ProviderError, UnboundProvider
from src.skills.catalog import Catalog
from src.skills.loader import SkillConfig

from .approvals import ApprovalStore
from .bot import Bot
from .bot_prompts import BotPrompt, parse as parse_bot_prompt, save as save_bot_prompt
from .bot_sync import flags as bot_flags
from .host_deps import refresh_windows_path
from .mcp_client import McpRegistry, load_config as load_mcp_config
from .mcp_keys import McpKeys
from .user_mcps import UserMcps
from . import telemetry
from . import allowed_folders
from .allowed_folders import AllowedFolders
from .magick_guard import Folders as GuardFolders, MagickGuard, MagickRunner
from .ocr_guard import OcrGuard
from .write_guard import ShellWriteCheck
from .sandbox import ShellSandbox
from . import (design_images, design_sites, design_parts, design_studio, design_systems, studio_help,
               studio_helpers, tool_paths)
from .studio_helpers import PartTurn
from .agent_clis import Agents
from .delegation import Delegator, Runner as DelegateRunner
from src.vault_settings import discovered_skills_dir, settings_dir, tuner_dir
from .onboarding import ASSISTANT_ID, Interviewer
from .config import HarnessConfig
from .conversations import Conversation, ConversationStore, Conversations, cut_short_marker
from .dream_routes import dream_router
from .design_routes import design_router
from .memory_routes import memory_router
from .ops_routes import ops_router
from .room_routes import room_router
from .settings_routes import settings_router
from .model_retire import retire_router
from .upload_routes import upload_router
from . import chat_files, chat_turn, thumbnails
from .phone_speech_routes import phone_speech_router
from .speech_routes import speech_router
from .loop import Session, SessionState, TaskLoop
from .scheduler import Routine, RoutineError, RoutineStore, Scheduler
from .media import MediaConsent, MediaProxy, MediaRefused, trusted_hosts
from .pause import PauseController
from src.context.compaction import Compactor
from src.context.protected import ProtectedBlock, ScopeGuard
from src.decider.supervisor import LoopSupervisor
from src.generation.generator import Generator
from src.events.calendar_tools import CalendarTools
from src.events.discover_routes import discover_router
from src.events.eventbrite import SourceError
from src.events.facebook_routes import facebook_router
from src.events.morning_digest import MorningDigest, morning_router
from src.events.routes import NothingIn, calendar_router
from src.events.service import CalendarService
from src.events.discovery import MANAGED_BY as EVENTS_MANAGED_BY, Discovery
from src.mail.routes import mail_router
from src.mail.service import MailService
from src.telnyx.routes import telnyx_router
from src.telnyx.service import TelnyxService
from src.unifi import UniFiService, UniFiTools, unifi_router
from src.webcam import WebcamService, WebcamTools, webcam_router
from src.sonos.routes import sonos_router
from src.sonos.service import SonosService
from src.sonos.tools import SonosTools
from src.briefing import content as briefing_content
from src.briefing.routes import briefing_router
from src.briefing.service import BriefingService
from src.speakers.routes import speakers_router
from src.speakers.service import SpeakerService
from src.music.routes import music_router
from src.music.service import MANAGED_BY as MUSIC_MANAGED_BY, MusicService
from src.generation.images import GROUP as IMAGE_GROUP, MAX_REFERENCES, ImageConfig, ImageGenerator, reference_type
from src.generation.speech import LOCAL as LOCAL_SPEECH
from src.generation.speech import Speech, SpeechConfig
from src.kokoro.engine import KokoroEngine
from src.kokoro.model import KokoroModel
from src.obsidian import ObsidianService, obsidian_router
from src.obsidian.service import LIBRARIAN_ID, LIBRARIAN_PROMPT_PATH, OBSIDIAN_SKILLS_DIR
from src.phonon.files import PhononFiles
from src.phonon.stt_files import SttFiles
from src.providers.models import ModelLister
from src.providers.retire import may_be_missing
from src.providers.probe import CONTEXT_TIMEOUT, ProbeJobs, measure_context
from src.providers.openrouter import OpenRouterHttp
from src.providers import local_context, lmstudio
from .summary_context import SummaryContext
from src.providers.store import ProviderStore, ProviderStoreError
from .model_roles import ROLE_LABELS, Choice, ModelRoles, load_bot_models, save_bot_models
from .models_setup import (DREAM_TIMEOUT_S, build as build_models, check_choice, default_models, dream_extras, dream_provider,
                           make_provider, roles_from_config)
from .stubs import InjectAllSelector
from src.rooms.orchestrator import Orchestrator
from src.rooms.room import Attachment, RoomConfig, RoomService, workspace_file
from src.rooms.store import RoomStore
from src.skills.recorder import PlaywrightDriver, Recorder
from . import tool_output
from .tool_output import ToolOutputStore, spill_dir
from .tools import ToolRunner
from .turn_notes import TurnNotes, outcome_of

# A bot-made page shown as a thumbnail: its own inline script, style and images run; nothing loads from anywhere.
PREVIEW_CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
               "img-src data: blob:; font-src data:")
OPEN_POLICY = "sandbox allow-scripts"  # an opened page: off this origin, but its scripts may reach the network
# every type a browser will run as a page (script, or markup that can carry it): served under PREVIEW_CSP unless opened
CLOSED_SUFFIXES = chat_files.CLOSED_SUFFIXES
THUMB_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff"}  # attached pictures the chat gets a copy of


class OpenTokens:
    """Single-use tokens that open one bot-made page under OPEN_POLICY. Only the viewer asks for one, on the
    user's click; a page served closed cannot reach the harness to ask. In memory: a restart drops them all."""

    def __init__(self, ttl: float = 60.0, cap: int = 256) -> None:
        self.ttl, self.cap = ttl, cap
        self.clock: Callable[[], float] = time.monotonic
        self._tokens: OrderedDict[str, tuple[tuple[str, str, str], float]] = OrderedDict()

    def issue(self, key: tuple[str, str, str]) -> str:
        """A token for one attachment: `key` is (route kind, owner id, attachment id)."""
        token = secrets.token_urlsafe(24)
        self._tokens[token] = (key, self.clock())
        while len(self._tokens) > self.cap:
            self._tokens.popitem(last=False)  # the oldest goes first
        return token

    def redeem(self, token: str, key: tuple[str, str, str]) -> bool:
        """Consumes `token` whatever it names: a page that reloads with a spent token is served closed."""
        found = self._tokens.pop(token, None)
        return found is not None and found[0] == key and self.clock() - found[1] <= self.ttl

if TYPE_CHECKING:  # built only on a store that can attach
    from src.memory.extract_queue import ExtractQueue
    from src.memory.profile import ProfileMemory

    from .model_retire import ModelRetirer

OWNER_FACT = re.compile(r"The user's name is (.+)\.")  # the old interview's name fact (source "onboarding:name")


@dataclass
class Harness:
    config: HarnessConfig
    provider: Provider | None  # None -> UnboundProvider until Settings binds one
    ledger: Ledger
    catalog: Catalog
    scorer: Scorer | None = None  # None -> inject-all selector, no fit engine
    approvals: ApprovalStore = field(default_factory=ApprovalStore)
    tools: ToolRunner | None = None
    output_store: ToolOutputStore | None = None  # redacted 24h spilled tool outputs; kept across a rebind
    pause: PauseController | None = None
    router: CatalogRouter | None = None
    fit: FitEngine | None = None
    loop: TaskLoop | None = None
    compactor: Compactor | None = None
    supervisor: LoopSupervisor | None = None
    rooms: RoomService | None = None
    room_store: RoomStore | None = None  # built with the first RoomService; a rebind reuses it
    conversations: Conversations | None = None  # each bot's running threads of tasks; a rebind reuses it
    turn_notes: TurnNotes | None = None  # each bot's note to its next turn in a conversation (one-to-one and rooms)
    orchestrator: Orchestrator | None = None  # routes ZenBot messages into topic rooms; needs a scorer
    memory: MemoryGraph | None = None
    cache: SessionCache = field(default_factory=SessionCache)
    recall: MemoryRecall | None = None
    ingestor: Ingestor | None = None
    importer: DirImporter | None = None  # directory imports; each run gets its own Ingestor scoped to the picked dir
    interviews: Interviewer | None = None  # the onboarding interview
    scans: ScanStore = field(default_factory=ScanStore)
    markdownify: Any = None  # async call(tool_name, filepath) -> markdown, bound to the markdownify MCP when connected
    mcps: McpRegistry | None = None  # built in the app lifespan from config.mcp_config
    recorder: Recorder | None = None
    recorder_driver: Any = None  # a BrowserDriver; None -> Playwright when installed
    recorder_autodetect: bool = True
    bots: dict[str, Bot] = field(default_factory=dict)
    sessions: dict[str, Session] = field(default_factory=dict)
    tasks: dict[str, asyncio.Task[Any]] = field(default_factory=dict)
    scope_guards: dict[str, ScopeGuard] = field(default_factory=dict)
    warmup: Warmup | None = None  # the memory store's cold start, run as a task when the app starts
    # the owner's profile (people and org registries) is built on every memory backend; the background
    # extraction queue only on a store that can attach, so it is None on the local JSON store, where shared
    # writes go straight to memory as they always did
    profile: ProfileMemory | None = None
    extract_queue: ExtractQueue | None = None
    learner: Learner | None = None  # the learn_page tool: a fetched page teaches memory what touches a known org, person, or product
    images: ImageGenerator | None = None  # the image.generate tool; only a bot naming `image` in its mcps gets it
    speech: Speech | None = None  # reading replies aloud: the Narrator, then the speech model (POST /speech)
    phonon_files: PhononFiles | None = None  # Phonon's files, served to paired phones (/speech/phone/...)
    stt_files: SttFiles | None = None  # Moonshine Tiny + Silero VAD files, served to paired phones (/speech/phone/stt/...)
    obsidian: ObsidianService | None = None  # Obsidian local knowledgebase detection, CLI search, Librarian/skills gating
    _obsidian_owned_skills: set[str] = field(default_factory=set, init=False, repr=False)
    _obsidian_detached: dict[str, set[str]] = field(default_factory=dict, init=False, repr=False)
    agents: Agents | None = None  # Claude Code and Codex: where they are, sign-in, switches (agent_clis.py)
    delegator: Delegator | None = None  # the delegate tool: hands a job to an agent that is on; a rebind keeps it
    music: MusicService | None = None  # music discovery: settings, Discogs token, atlas, digests, the /music routes
    calendar: CalendarService | None = None  # the built-in calendar: its store, Google sync, the /calendar routes
    calendar_tools: CalendarTools | None = field(default=None, repr=False)  # read-only calendar tools for bots
    discover: Discovery | None = None  # event discovery: the Eventbrite pool, the scout's tools and routine, the digests
    mail: MailService | None = None  # AgentMail: ZenBot's own inbox, read-only, the /agentmail routes (no bot tool)
    telnyx: TelnyxService | None = None  # Telnyx: calendar reminders by text to the owner's phone, the /telnyx routes (no bot tool)
    unifi: UniFiService | None = None  # UniFi: read-only local console monitoring, Protect doorbell watcher, /unifi routes
    unifi_tools: UniFiTools | None = field(default=None, repr=False)  # built-in read-only unifi_monitor tools
    webcam: WebcamService | None = None  # Webcam: local camera capture, YuNet/SFace face recognition, presence alerts, /webcam routes
    webcam_tools: WebcamTools | None = field(default=None, repr=False)  # built-in webcam presence tools
    sonos: SonosService | None = None  # Sonos: the speakers found on the home network, the sonos tools, the /sonos routes
    speakers: SpeakerService | None = None  # Wi-Fi speakers: AirPlay, Chromecast and DLNA found, the default speaker, /speakers
    sonos_tools: SonosTools | None = field(default=None, repr=False)  # built once; a rebind keeps it (one lock)
    briefing: BriefingService | None = None  # the spoken morning briefing on the Sonos speakers (no bot tool)
    dreamer: Dreamer | None = None  # dreaming: learns facts from the user's own messages while idle; built once, a rebind keeps it
    tuner_state: TunerState | None = None  # SkillTuner's marks, needs and budget, <vault>-ledger/skilltuner.json
    suggestions: SuggestionStore | None = None  # skills SkillTuner found, waiting for the owner, in <vault>-skilltuner/
    skill_watcher: SkillWatcher | None = None  # keeps the catalog in step with <vault>-skills/discovered/; built once
    tuner: SkillTuner | None = None  # SkillTuner: finds skills while ZenBot dreams, run by the dreamer; built once
    prompt_tuner_state: PromptTunerState | None = None  # PromptTuner's marks and known fingerprints, <vault>-ledger/prompttuner.json
    prompt_suggestions: PromptSuggestionStore | None = None  # proposed bot prompt tweaks waiting for owner approval
    prompt_tuner: PromptTuner | None = None  # PromptTuner: proposes approval-gated bot prompt tweaks while ZenBot dreams
    summary_provider: Provider | None = None  # runs the summary model when it lives on another provider than chat; None: the chat provider
    provider_store: ProviderStore | None = None  # vault-settings/providers.json: providers, their keys, their enabled models
    model_lister: ModelLister = field(default_factory=ModelLister)
    probes: ProbeJobs = field(default_factory=ProbeJobs)  # one model capability test at a time (id-only providers)
    openrouter_ref: str | None = None  # the key ref for what only OpenRouter serves (Hindsight's LLM); None: config.key_ref
    bot_models: dict[str, Choice] | None = None  # bot id -> its own model (Edit bot), from vault-settings/bot-models.json
    retirer: "ModelRetirer | None" = None  # moves saved choices off retired models; made by build_harness
    _bot_providers: dict[str, tuple[tuple, Provider]] = field(default_factory=dict, init=False, repr=False)  # provider id -> (its settings, a client)
    _dream_gen: tuple[tuple, Generator] | None = field(default=None, init=False, repr=False)  # (the dream choice's settings, its generator)
    _tuner_gen: tuple[tuple, Provider] | None = field(default=None, init=False, repr=False)  # (the dream choice's settings, SkillTuner's client)
    _tuner_http: Any = field(default=None, init=False, repr=False)  # the CaseMark connector's own client, made on first use
    _github_http: Any = field(default=None, init=False, repr=False)  # the GitHub connector's own client, made on first use
    github: GitHubSkills | None = None  # the owner's GitHub repositories as a skill source; built once with the tuner
    repo_tasks: set = field(default_factory=set, init=False, repr=False)  # owner-started repository reads under way
    media: MediaProxy | None = None  # remote images, video and PDFs for the chat; trusted hosts at once, others on a click
    task_attachments: dict[str, list[Attachment]] = field(default_factory=dict)  # session id -> files attached in a one-to-one task
    # chat upload id -> how many task routes are sending it right now: not deletable or sweepable while above 0
    sending_uploads: Counter[str] = field(default_factory=Counter)
    # held for each check-and-act on uploads: a send's claim, DELETE's check and removal, the sweep's per folder
    uploads_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)
    part_turns: dict[str, PartTurn] = field(default_factory=dict)  # session id -> a helper's turn on a design: its worksheet and changes
    summary_context: SummaryContext | None = None  # the summary model's window; made once, kept across a rebind
    auth: api_auth.ApiAuth | None = field(default=None, repr=False)  # the API's token and URL signatures; made once, kept across a rebind
    phones: PhoneStore | None = field(default=None, repr=False)  # the paired phones; made once, kept across a rebind
    pairing: Pairing | None = field(default=None, repr=False)  # the one live pairing code; made once, kept across a rebind
    tailscale: TailscaleService | None = field(default=None, repr=False)  # Tailscale's state and the serve switch; made once
    # the phone address, None unless serve is on; defaults to the service's (tests may replace it)
    tailscale_address: Callable[[], str | None] | None = field(default=None, repr=False)
    _warm_tasks: set = field(default_factory=set, init=False, repr=False)
    summary_measure: Any = field(default=None, init=False, repr=False)  # the summary model's context test under way
    summary_misses: set = field(default_factory=set, init=False, repr=False)  # (provider, base_url, model) found nothing this run
    _measuring: Any = field(default=None, init=False, repr=False)  # (provider, model) the last measurement was about
    _measure_closed: bool = field(default=False, init=False, repr=False)  # shutdown: no measurement starts again
    _last_routed_at: datetime | None = field(default=None, init=False)  # last /orchestrate that put a message in a room
    _token_subs: dict[str, list[asyncio.Queue[str]]] = field(default_factory=dict, init=False, repr=False)

    def emit_token(self, session_id: str, bot_id: str, text: str) -> None:
        """Broadcast an ephemeral streaming token delta to live SSE subscribers (never written to the ledger)."""
        if not text:
            return
        for q in list(self._token_subs.get(session_id, ())):
            q.put_nowait(text)

    def subscribe_tokens(self, session_id: str) -> asyncio.Queue[str]:
        q: asyncio.Queue[str] = asyncio.Queue()
        self._token_subs.setdefault(session_id, []).append(q)
        return q

    def unsubscribe_tokens(self, session_id: str, q: asyncio.Queue[str]) -> None:
        subs = self._token_subs.get(session_id)
        if not subs:
            return
        with suppress(ValueError):
            subs.remove(q)
        if not subs:
            self._token_subs.pop(session_id, None)

    def _context_window_for(self, bot: Bot) -> int | None:
        """The active chat model's context length (in tokens) for `bot`, using the same validated fallback
        as `_model_for` so compaction tracks the model that will actually run."""
        if self.provider_store is None:
            return None
        choice = (self.bot_models or {}).get(bot.id)
        if choice is not None:
            try:
                check_choice(self.provider_store, choice, "text", f"{bot.name}'s model")
            except ProviderStoreError:
                choice = None
        choice = choice or self.model_roles().chat
        if choice is None:
            return None
        entry = self.provider_store.entries.get(choice.provider)
        info = entry.model(choice.model) if entry is not None else None
        ctx = getattr(info, "context_length", None)
        return ctx if isinstance(ctx, int) and ctx > 0 else None

    def __post_init__(self) -> None:
        c = self.config
        if self.auth is None:
            token = c.api_token or api_auth.new_token()
            exclusion.register_secret_value(token)  # before anything can log it
            self.auth = api_auth.ApiAuth(token)
        if self.phones is None:
            self.phones = PhoneStore(c.vault_root)
        if self.pairing is None:
            self.pairing = Pairing()
        if self.tailscale is None:
            # the default binary lookup only: tests make it find nothing (tests/conftest.py _tailscale_inert)
            self.tailscale = TailscaleService(TailscaleCli(), c.port, self.ledger, on_change=self._tailscale_changed,
                                              https=ServePort(settings_dir(c.vault_root) / SERVE_PORT_FILE))
        if self.tailscale_address is None:
            self.tailscale_address = lambda: self.tailscale.state.address if self.tailscale.state.state == "on" else None
        self.auth.phones = self.phones
        self.provider = self.provider or UnboundProvider()
        if self.provider_store is None:
            self.provider_store = ProviderStore(c.vault_root).load()
            self.provider_store.seed(c.key_ref, default_models(c))
        if self.bot_models is None:
            self.bot_models = load_bot_models(c.vault_root)
        summaries = self.summary_provider or self.provider
        if self.output_store is None:
            self.output_store = ToolOutputStore(spill_dir(c.vault_root), redactor=self.ledger.filter)
        if self.tools is None:
            c.shell_cwd.mkdir(parents=True, exist_ok=True)  # <vault>/workspace by default: the bots' working folder
            self.tools = ToolRunner(
                c.shell_cwd,
                c.shell_timeout,
                sandbox=ShellSandbox(self.reach),
                output_store=self.output_store,
                output_cap=c.tool_output_cap,
                tokrim_path=(lambda: tool_output.resolve_tokrim(c.vault_root)) if c.tokrim_enabled else None,
            )
        if self.output_store is not None:
            self.output_store.register(self.tools)
        self.pause = self.pause or PauseController(self.ledger, self.provider)
        self.media = self.media or MediaProxy(trusted_hosts())
        if self.scorer is not None:
            band = BandConfig(c.band_width, c.band_k_skill, c.low_confidence)
            self.router = self.router or CatalogRouter(
                self.scorer, self.catalog, self.ledger,
                RouterConfig(band, {"skill": c.band_k_skill, "mcp": c.band_k_mcp}, c.router_fail_open, {"mcp": c.mcp_floor}),
            )
            self.fit = self.fit or FitEngine(self.scorer, self.ledger, FitConfig(c.fit_tie_width, max_per_bot=c.max_skills_per_bot))
            self.supervisor = self.supervisor or LoopSupervisor(self.scorer, self.ledger, self.pause)
        if self.summary_context is None:
            self.summary_context = SummaryContext(
                entry=self._summary_entry(self.model_roles()), model=c.summary_model,
                key=self._summary_key, client=lmstudio.new_client(), saved=self._summary_saved)
        self.compactor = self.compactor or Compactor(
            Generator(summaries, model=c.summary_model, context=self.summary_context), self.ledger,
            on_overrun=self._compaction_overrun, on_success=self.summary_context.record_success)
        selector = self.router or InjectAllSelector()
        self.memory = self.memory or MemoryGraph(make_store(c.vault_root / 'memory'), self.ledger)
        summarizer = self.ingestor.generator if self.ingestor else Generator(summaries, model=c.summary_model)
        if self.profile is None:
            self.profile, self.extract_queue = self._profile_memory(summarizer.chunk_chars)
        self.recall = self.recall or MemoryRecall(self.memory, self.cache, self.scorer, self.ledger, RecallConfig())
        self.recall.profile, self.recall.extract_queue = self.profile, self.extract_queue
        self.warmup = self.warmup or Warmup(self.memory, self.ledger, bound=lambda: self.bound)
        if self.ingestor is None:
            converters: list[Any] = [PlainConverter(), MarkitdownConverter()] + ([MarkdownifyConverter(self.markdownify)] if self.markdownify else [])
            self.ingestor = Ingestor(c.vault_root, CompositeConverter(converters), summarizer, self.memory, self.ledger,
                                     extract_queue=self.extract_queue)
        if self.learner is None:
            self.learner = Learner(c.vault_root, summarizer, self.profile, self.extract_queue, self.approvals, self.ledger,
                                   bound=lambda: self.bound)
        else:  # __post_init__ runs again on a rebind (new provider, same ToolRunner) and when the markdownify MCP connects
            self.learner.generator = summarizer
        self.learner.register(self.tools)
        if self.importer is None:
            harness = self  # the lifespan rebuilds self.ingestor once the MCPs connect: resolve it per import, not at build time

            def make_ingestor(allowed: list[Path]) -> Ingestor:
                shared = harness.ingestor
                return Ingestor(c.vault_root, shared.converter, shared.generator, shared.graph, harness.ledger, sync_log=shared.sync_log,
                                allowed=allowed, offload=True, extract_queue=shared.extract_queue)

            self.importer = DirImporter(make_ingestor, self.ledger)
        if self.agents is None:
            self.agents = Agents(c.vault_root)
        if self.delegator is None:  # kept across a rebind, so a run in flight stays stoppable
            self.delegator = Delegator(c.vault_root, self.agents, self.reach,
                                       DelegateRunner(self.agents, self.ledger, timeout=c.delegate_timeout),
                                       in_routine=self._in_routine, conversation_of=self._conversation_of)
        self.loop = self.loop or TaskLoop(
            self.provider, self.ledger, self.approvals, self.tools, self.pause, selector=selector, max_steps=c.max_steps,
            compactor=self.compactor, supervisor=self.supervisor, recall=self.recall, model_for=self._model_for,
            write_check=ShellWriteCheck(lambda: self.scorer, self.reach, self.tools.cwd, self.ledger, c.shell_write_pass),
            delegate_check=self.delegator.needs_approval, on_provider_error=self._provider_error,
            on_delta=self.emit_token, context_window_for=self._context_window_for,
        )
        self.interviews = self.interviews or Interviewer(self.provider, self.memory, self.ledger, model=c.model,
                                                       profile=self.profile, extract_queue=self.extract_queue)
        if self.rooms is None:
            first = self.room_store is None
            self.room_store = self.room_store or RoomStore(ledger_path_for(c.vault_root) / "rooms")
            self.rooms = RoomService(self.ledger, self.loop, self.bots, RoomConfig(), sessions=self.sessions, tasks=self.tasks,
                                     store=self.room_store)
            if first:  # a rebind carries the room dict across instead of reloading
                self.rooms.load()
        if self.conversations is None:
            self.conversations = Conversations(ConversationStore(ledger_path_for(c.vault_root) / "conversations"), self.ledger)
            self.conversations.load()
        self.rooms.attachable = self.attachable
        self.rooms.attach_target = self.attach_target
        self.rooms.room_images = self.room_images
        self.rooms.register_tools(self.tools, elsewhere=self.attach)  # idempotent: a rebind re-registers them on the new rooms
        if self.turn_notes is None:
            self.turn_notes = TurnNotes(self.compactor.generator, self.ledger)
        self.turn_notes.generator = self.compactor.generator  # the summary model writes notes too
        self.rooms.notes = self.turn_notes
        if self.images is None:
            self.images = ImageGenerator(ImageConfig.load(c.vault_root), self.tools.cwd, key_ref=self._image_key_ref,
                                         bound=lambda: self._image_key_ref() is not None, ledger=self.ledger,
                                         provider_kind=self._provider_kind)
            if self.images.config.enabled and self.images.provider is None:
                print(f"image generation off: unknown image provider {self.images.config.provider!r}", flush=True)
        if self.speech is None:
            local_model = KokoroModel(c.vault_root, ledger=self.ledger)
            self.speech = Speech(SpeechConfig.load(c.vault_root), key_ref=self._speech_key_ref,
                                 provider_kind=self._provider_kind, ledger=self.ledger,
                                 local=KokoroEngine(local_model), local_model=local_model)
        if self.phonon_files is None:
            self.phonon_files = PhononFiles(c.vault_root, ledger=self.ledger)
        if self.stt_files is None:
            self.stt_files = SttFiles(c.vault_root, ledger=self.ledger)
        if self.obsidian is None:
            self.obsidian = ObsidianService(c.vault_root, ledger=self.ledger, on_change=self._sync_obsidian)
        if isinstance(self.recall, MemoryRecall):
            self.recall.obsidian_search = self.obsidian.search_snippets
        self.images.workspace = self.tools.cwd
        self.images.attach = self.tools.fn("attach_file")
        self.images.allowed = self.makes_images  # PicassoBot's alone: offered and answered only to a bot naming it
        self.images.read_reference = self.image_reference
        self.images.register(self.tools, self.catalog)  # idempotent, like the room tools
        self.delegator.register(self.tools)  # idempotent; offered only while an agent is on
        register_memory_search(self.tools, self.memory, self.ledger,
                               timeout=self.recall.config.graph_timeout if isinstance(self.recall, MemoryRecall) else 20.0,
                               obsidian_search=self.obsidian.search_snippets if self.obsidian is not None else None)
        self._sync_obsidian(self.obsidian.active if self.obsidian is not None else False)
        self.tools.register(  # idempotent; offered only to a studio bot in its own design conversation
            "design_add_image",
            "Put a picture in this design's images folder so the page can show it. Give the path of a PNG, JPEG, "
            "WebP or GIF you may read (an upload, or a file in the vault or an allowed folder), or the https address "
            "of one on a trusted image host such as images.pexels.com, which is downloaded. The answer is the "
            "name to use: reference it as <img src=\"images/<name>\"> with the quotes, and never write a picture "
            "as data: text.",
            {"type": "object", "properties": {
                "path": {"type": "string", "description": "the picture: a full path, relative to your working folder, "
                                                          "or an https address on a trusted image host"},
                "name": {"type": "string", "description": "optional name for the picture; it is made lower case and kept safe"},
            }, "required": ["path"]},
            self._design_add_image_tool,
            offered=lambda _bot, session_id: (self._studio_session(session_id) is not None
                                              or self._part_turn(session_id, "images") is not None),
        )
        self.tools.register(  # idempotent; offered only to a helper's turn on a design's text
            "design_set_text",
            "Set the text of one element on your list in the design. Give its id (the word in brackets) and the new "
            "text, as plain text: no HTML. A later call for the same id replaces the earlier one. The design is "
            "changed when you finish.",
            {"type": "object", "properties": {
                "id": {"type": "string", "description": "the element's id from your list, without the brackets"},
                "text": {"type": "string", "description": "the new text, plain"},
            }, "required": ["id", "text"]},
            self._design_set_text_tool,
            offered=lambda _bot, session_id: self._part_turn(session_id, "text") is not None,
        )
        self.tools.register(  # idempotent; offered only to a helper's turn on a design's pictures
            "design_set_image",
            "Set the picture of one element on your list in the design. Give its id (the word in brackets) and the "
            "path of a PNG, JPEG, WebP or GIF: one already in the design's images folder, or one you may read, which "
            "is copied in. Optionally give new alt text, plain. A later call for the same id replaces the earlier "
            "one. The design is changed when you finish.",
            {"type": "object", "properties": {
                "id": {"type": "string", "description": "the element's id from your list, without the brackets"},
                "path": {"type": "string", "description": "the picture: a full path, designs/<folder>/images/<name>, "
                                                          "or relative to your working folder"},
                "alt": {"type": "string", "description": "optional new alt text, plain"},
            }, "required": ["id", "path"]},
            self._design_set_image_tool,
            offered=lambda _bot, session_id: self._part_turn(session_id, "images") is not None,
        )
        if self.music is None:
            self.music = MusicService(c, self.ledger, self.memory, self.tools, self.catalog)
        self.music.register()  # the music tools appear only when music is on and the token is set
        if self.calendar is None:
            self.calendar = CalendarService(c, self.ledger)  # no network until Google is connected
        if self.calendar_tools is None:
            self.calendar_tools = CalendarTools(self.calendar)
        self.calendar_tools.register(self.tools, self.catalog)  # read-only calendar tools; never writes or triggers push
        if self.mail is None:
            self.mail = MailService(c.vault_root, self.ledger)  # no network until a key is saved
        if self.telnyx is None:  # no network until a key is saved; reads the calendar each pass
            self.telnyx = TelnyxService(c.vault_root, self.ledger, lambda: self.calendar.store)
        if self.sonos is None:
            self.sonos = SonosService(c.vault_root, self.ledger)  # no network until start() in the lifespan
        # the sonos tools exist only while a speaker answers, and never in a bot room's turn. Built once: the Sonos
        # page's router, the bot tools and the briefing's announce share its one lock and settled event, so a rebind
        # only registers them again
        if self.sonos_tools is None:
            self.sonos_tools = SonosTools(self.sonos, in_room=lambda sid: bool((s := self.sessions.get(sid)) and s.room_id))
        self.sonos.on_change = lambda _found: self.sonos_tools.register(self.tools, self.catalog)
        self.sonos_tools.register(self.tools, self.catalog)
        if self.briefing is None:  # built once; each dependency is read at call time
            self.briefing = BriefingService(
                c.vault_root, self.ledger,
                build=lambda now, jokes: briefing_content.build(self, now, jokes),
                say=lambda text: self.speech.say(text),
                announce=lambda names, wav, volume: self.sonos_tools.announce(names, wav, volume),
                sonos=self.sonos, speech_ready=lambda: self.speech.can_say() is None,
                hosted=lambda: self.speech.hosted())
        if self.unifi is None:  # built once; reads .env/saved key & delegates speech/Sonos/Telnyx at call time
            self.unifi = UniFiService(
                c.vault_root, self.ledger,
                say=lambda text: self.speech.say(text),
                announce=lambda names, wav, volume: self.sonos_tools.announce(names, wav, volume, title="ZenBot doorbell alert"),
                sonos=self.sonos,
                speech_ready=lambda: self.speech.can_say() is None,
                send_sms=lambda key, kind, text: self.telnyx.send_alert(key, kind, text),
                sms_ready=lambda: self.telnyx.alert_ready())
        if self.unifi_tools is None:
            self.unifi_tools = UniFiTools(self.unifi)
        self.unifi.on_change = lambda _active: self.unifi_tools.register(self.tools, self.catalog)
        self.unifi_tools.register(self.tools, self.catalog)
        if self.webcam is None:  # built once; delegates local speech & Hindsight profile at call time
            self.webcam = WebcamService(
                c.vault_root, self.ledger,
                say=lambda text: self.speech.say(text),
                speech_ready=lambda: self.speech.can_say() is None,
                profile=lambda: self.profile,
                remember=lambda text, entities: self.remember(
                    text, SHARED, bot_id="webcam", source="webcam", entities=entities, tier=Tier.project,
                ))
        if self.webcam_tools is None:
            self.webcam_tools = WebcamTools(self.webcam)
        self.webcam.on_change = lambda _active: self.webcam_tools.register(self.tools, self.catalog)
        self.webcam_tools.register(self.tools, self.catalog)
        if self.speakers is None:  # nothing listens until a speaker type is switched on
            self.speakers = SpeakerService(c.vault_root, self.ledger, sonos_addresses=self._sonos_addresses)
        if self.discover is None:
            self.discover = Discovery(c, self.ledger, self.calendar)
            self.discover.tools, self.discover.catalog = self.tools, self.catalog
            self.discover.bot_lookup = lambda bot_id: self.bots.get(bot_id)
        self.discover.register()  # the scout's tools appear only while discovery is on with a place set
        if self.tuner is None:  # once, like the dreamer that runs it; what it asks for is read at call time
            self.tuner_state = self.tuner_state or TunerState(ledger_path_for(c.vault_root) / "skilltuner.json")
            if self.suggestions is None:  # built once, before any pass: staging a crash left behind goes now
                self.suggestions = SuggestionStore(tuner_dir(c.vault_root))
                self.suggestions.sweep_temp(
                    lambda name: self.ledger.append(Kind.skilltuner, "", "", event="error", reason="sweep", error=name))
            state = self.tuner_state

            def today() -> str:
                return date.today().isoformat()

            source = CaseMark(self._tuner_client, on_send=lambda: state.spend(today()))  # the budget on today's date
            if self.github is None:  # its stored lists sit in the ledger folder, which no bot reaches
                self.github = GitHubSkills(
                    GitHub(self._github_client, on_send=lambda kind: state.spend_github(today(), kind)),
                    RepoStore(ledger_path_for(c.vault_root) / "skilltuner-repos"),
                    lambda: self.tuner.settings.repos if self.tuner is not None else [], time.time)
            self.tuner = SkillTuner(vault_root=c.vault_root, state=state, store=self.suggestions, source=source,
                                    ledger=self.ledger, conversations=self._dream_conversations, catalog=self.catalog,
                                    model=self._tuner_model, scorer=lambda: self.scorer, bot=self._tuner_bot,
                                    clean=self._tuner_clean, today=today, config=self.skill_config, github=self.github)
        if self.skill_watcher is None:
            self.skill_watcher = SkillWatcher(discovered_skills_dir(c.vault_root), self.catalog, lambda: list(self.bots.values()),
                                              self.ledger, self.skill_config, on_change=lambda: self.router.bump_scope() if self.router is not None else None)  # a same-size edit must not keep a stale score
        if self.prompt_tuner is None:
            self.prompt_tuner_state = self.prompt_tuner_state or PromptTunerState(ledger_path_for(c.vault_root) / "prompttuner.json")
            self.prompt_suggestions = self.prompt_suggestions or PromptSuggestionStore(c.vault_root)
            self.prompt_tuner = PromptTuner(
                vault_root=c.vault_root,
                state=self.prompt_tuner_state,
                store=self.prompt_suggestions,
                conversations=self._dream_conversations,
                bots=lambda: self.bots,
                tuner_bot=self._prompt_tuner_bot,
                model=self._prompt_tuner_model,
                clean=self._tuner_clean,
                ledger=self.ledger,
                servers=self.catalog.mcps,
                group_of=self.tools.group_of,
            )
        if self.dreamer is None:  # once: a rebind keeps it, and what it asks for is read from the harness at call time
            self.dreamer = Dreamer(vault_root=c.vault_root, marks=DreamMarks(ledger_path_for(c.vault_root) / "dreams.json"),
                                   ledger=self.ledger, conversations=self._dream_conversations,
                                   generator=self._dream_generator, profile=lambda: self.profile,
                                   queue=lambda: self.extract_queue, busy=self.busy, tuner=self.tuner,
                                   prompt_tuner=self.prompt_tuner)
        if self.scorer is not None:
            self.orchestrator = self.orchestrator or Orchestrator(
                self.scorer, self.rooms, self.bots, self.ledger, Generator(summaries, model=c.summary_model).room_topic, ASSISTANT_ID,
                attach=self.routed_file)
            self.rooms.on_lead_post = self.orchestrator.refresh_topic
        if self.recorder is None:
            driver = self.recorder_driver
            if driver is None and self.recorder_autodetect and PlaywrightDriver.available():
                driver = PlaywrightDriver()
            self.recorder = Recorder(driver, self.ledger) if driver is not None else None

    def _profile_memory(self, chunk_chars: int) -> tuple[ProfileMemory, ExtractQueue | None]:
        """The registries sit under `<memory>/<backend>/` (`hindsight/` on the Hindsight store;
        `local/` on the JSON store). The queue's pending
        file sits with them, and the queue exists only on a store that can attach (Hindsight): the
        local store has no graph extraction to run. The routing call uses the
        extraction model (spec 6a), named without the `openrouter/` prefix
        litellm needs, through the harness provider; a store without a
        config falls back to the summary model."""
        from src.memory.extract_queue import ExtractQueue, vault_text
        from src.memory.profile import ProfileMemory
        from src.memory.registry import OrgRegistry, PeopleRegistry
        from src.memory.router import StoreRouter

        store = self.memory.store
        root = store.root / self.memory.kind
        if self.memory.kind == "hindsight":
            self._carry_over_registries(store.root / "cognee", root)  # the old cognee data folder
        llm_model = getattr(getattr(store, "config", None), "llm_model", None)
        model = llm_model.removeprefix("openrouter/") if llm_model else self.config.summary_model
        router = StoreRouter(self.summary_provider or self.provider, model, ledger=self.ledger, chunk_chars=chunk_chars)
        profile = ProfileMemory(self.memory, PeopleRegistry(root / "people.json"), OrgRegistry(root / "orgs.json"), router, self.ledger)
        if hasattr(store, "owner_source"):
            store.owner_source = profile.people.owner  # the store reads the live owner when it builds a retain's context
        if hasattr(store, "text_source"):
            vault_root = self.config.vault_root  # a resent document body is read from its vault copy, as a rebuild does
            store.text_source = lambda fact: vault_text(fact, vault_root)
        if not hasattr(store, "attach"):
            return profile, None
        return profile, ExtractQueue(root / "pending.json", profile, self.config.vault_root, self.ledger)

    def _carry_over_registries(self, old: Path, new: Path) -> None:
        """First run on Hindsight: the people and organization registries move
        over from the old cognee data folder. Only a file that is missing is copied, so
        this runs once and never overwrites; `pending.json` stays behind (its
        jobs name facts of that store)."""
        for name in ("people.json", "orgs.json"):
            src, dst = old / name, new / name
            if dst.exists() or not src.is_file():
                continue
            new.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            self.ledger.append(Kind.settings, "", "", event="registry_carried_over", file=name)

    def owner(self) -> dict[str, Any] | None:
        e = self.profile.people.owner() if self.profile else None
        return {"name": e.name, "aliases": list(e.aliases)} if e else None

    def profile_status(self) -> dict[str, Any]:
        return {"owner": self.owner(), "people": len(self.profile.people.all()),
                "orgs": [{"slug": o.slug, "name": o.name, "relation": o.relation} for o in self.profile.orgs.all()],
                "extraction": self.extract_queue.progress() if self.extract_queue else None}

    def bootstrap_owner(self) -> None:
        """An install from before the people registry: the old interview's
        "The user's name is X." fact names the owner, read once (the latest
        such fact wins). Once the owner is known this does nothing."""
        if self.profile is None or self.profile.people.owner() is not None:
            return
        named = [(f, m) for f in self.memory.facts(SHARED)
                 if f.source == "onboarding:name" and (m := OWNER_FACT.fullmatch(f.text.strip()))]
        if not named:
            return
        fact, m = max(named, key=lambda fm: fm[0].at)
        self.profile.people.set_owner(m.group(1).strip(), [])
        self.ledger.append(Kind.settings, "", "", event="owner_from_fact", fact_id=fact.id)

    async def remember(self, text: str, namespace: str, tier: Tier, *, bot_id: str, entities: list[str], source: str) -> Any:
        """A write from the API: `shared` goes through the profile when there is one; anything else as it always did."""
        if namespace == SHARED and self.profile is not None:
            from src.memory.extract_queue import remember_shared

            return await remember_shared(self.profile, self.extract_queue, text, bot_id=bot_id, source=source, entities=entities, tier=tier)
        # a store write can take tens of seconds: off the event loop, or every other request waits behind it
        return await asyncio.to_thread(self.memory.remember, text, namespace, tier, bot_id=bot_id, entities=entities, source=source)

    @property
    def skill_config(self) -> SkillConfig:
        return SkillConfig(self.config.max_skill_bytes, self.config.max_skills_per_bot)

    def add_bot(self, bot: Bot) -> Bot:
        self.bots[bot.id] = bot
        if bot.model is None and bot.id in (self.bot_models or {}):
            bot.model = self.bot_models[bot.id].to_dict()
        if (self.obsidian is not None and self.obsidian.active
                and bot.id in (ASSISTANT_ID, "research-partner")):
            cli_skill = self.catalog.skill("obsidian-cli")
            if cli_skill is not None:
                bot.attach_skill(cli_skill, self.config.max_skills_per_bot)
        return bot

    def _sync_obsidian(self, active: bool) -> None:
        """Enable or disable the bundled Obsidian skills and Librarian bot based on Obsidian availability.
        Tracks integration-owned skills so user-owned skills are never removed, restores saved Librarian edits
        and previously detached bot skill attachments when reactivating."""
        from src.skills.loader import load_dir as load_skills_dir
        from src.vault_settings import user_bots_dir

        loaded = [
            r.skill for r in load_skills_dir(
                OBSIDIAN_SKILLS_DIR,
                SkillConfig(max_bytes=self.config.max_skill_bytes, max_per_bot=self.config.max_skills_per_bot),
            ) if r.ok and r.skill is not None
        ]
        if active:
            for s in loaded:
                if self.catalog.skill(s.slug) is None:
                    self.catalog.add_skill(s)
                    self._obsidian_owned_skills.add(s.slug)
            cli_skill = self.catalog.skill("obsidian-cli")
            if cli_skill is not None:
                for bid in (ASSISTANT_ID, "research-partner"):
                    if bid in self.bots:
                        self.bots[bid].attach_skill(cli_skill, self.config.max_skills_per_bot)
            # Restore any integration-owned skills detached during an earlier deactivation
            for bid, slugs in list(self._obsidian_detached.items()):
                bot_obj = self.bots.get(bid)
                if bot_obj is None:
                    continue
                for slug in slugs:
                    sk = self.catalog.skill(slug)
                    if sk is not None:
                        bot_obj.attach_skill(sk, self.config.max_skills_per_bot)
            self._obsidian_detached.clear()
            if LIBRARIAN_ID not in self.bots:
                saved_path = user_bots_dir(self.config.vault_root) / f"{LIBRARIAN_ID}.md"
                prompt_path = saved_path if saved_path.is_file() else LIBRARIAN_PROMPT_PATH
                if prompt_path.is_file():
                    p = parse_bot_prompt(prompt_path.read_text(encoding="utf-8"), LIBRARIAN_ID)
                    bot = Bot(p.name, p.role, p.instructions, id=p.id, mcps=list(p.mcps or []),
                              always_skills=list(p.always_skills))
                    wanted = self.catalog.skills() if p.skills is None else [
                        s for s in (self.catalog.skill(ref) for ref in p.skills) if s is not None
                    ]
                    for sk in wanted:
                        bot.attach_skill(sk, self.config.max_skills_per_bot)
                    self.add_bot(bot)
        else:
            for slug in list(self._obsidian_owned_skills):
                self.catalog.remove_skill(slug)
                for b in self.bots.values():
                    if b.detach_skill(slug):
                        self._obsidian_detached.setdefault(b.id, set()).add(slug)
            self._obsidian_owned_skills.clear()
            if LIBRARIAN_ID in self.bots:
                del self.bots[LIBRARIAN_ID]

    def set_bot_model(self, bot: Bot, choice: Choice | None) -> None:
        """Give the bot its own model (an enabled text model on a usable provider), or None for the chat model.
        Raises ProviderStoreError when the choice cannot run."""
        if choice is not None:
            check_choice(self.provider_store, choice, "text", f"{bot.name}'s model")
            self.bot_models[bot.id] = choice
        else:
            self.bot_models.pop(bot.id, None)
        bot.model = choice.to_dict() if choice else None
        save_bot_models(self.config.vault_root, self.bot_models)

    def _model_for(self, bot: Bot) -> tuple[Provider, str | None]:
        """The provider and model a bot's task runs on: its own when it has one that can still run (the model
        enabled, the provider usable), else the harness's chat model."""
        choice = self.bot_models.get(bot.id) if self.bot_models else None
        if choice is None or self.provider_store is None:
            return self.provider, None
        try:
            e = check_choice(self.provider_store, choice, "text", f"{bot.name}'s model")
        except ProviderStoreError as ex:
            self.ledger.append(Kind.error, bot.id, "", where="bot_model", error=str(ex), action="running on the chat model")
            return self.provider, None
        chat = self.model_roles().chat
        if chat is not None and e.id == chat.provider:
            return self.provider, choice.model  # same provider as chat: the model rides on the request
        sig = (e.kind, e.base_url, self.provider_store.key_ref(e.id), e.no_key)
        hit = self._bot_providers.get(e.id)
        if hit is None or hit[0] != sig:
            hit = (sig, make_provider(self.provider_store, e, choice.model))
            self._bot_providers[e.id] = hit
        return hit[1], choice.model

    def _provider_error(self, bot: Bot, err: ProviderError) -> None:
        """A task's request failed: when it may mean "no such model", ask the retirer to read the lists soon, for the
        bot's own choice, else the chat model."""
        if self.retirer is None or not may_be_missing(err):
            return
        choice = self.bot_models.get(bot.id) if self.bot_models else None
        if choice is None:
            choice = self.model_roles().chat
        if choice is not None:
            self.retirer.hint(choice.provider, choice.model)

    def _dream_generator(self) -> Generator | None:
        """The dreaming model, or None with no Dreaming model chosen (never filled from another role); raises
        ProviderStoreError when the choice cannot run. The dreamer asks for it often (its rules are checked every
        few seconds during a call), so the client is built once and again only when the choice, its provider's
        settings or its stored key change."""
        roles = self.model_roles()
        choice = roles.dream
        if choice is None:
            self._dream_gen = None
            return None
        e = check_choice(self.provider_store, choice, "text", ROLE_LABELS["dream"])
        key = hashlib.sha256(e.key.encode()).hexdigest() if e.key else ""  # a changed key, without keeping it here
        m = e.model(choice.model)  # what a later test of the model found changes the request's optional fields
        sig = (choice.provider, choice.model, e.kind, e.base_url, self.provider_store.key_ref(e.id), key, e.no_key,
               m is not None and m.structured_output, m is not None and m.reasoning)
        if self._dream_gen is None or self._dream_gen[0] != sig:
            provider, model = dream_provider(self.provider_store, roles)
            self._dream_gen = (sig, Generator(provider, model=model))
        return self._dream_gen[1]

    def _tuner_bot(self) -> Bot | None:
        """The bot SkillTuner speaks as: `skill-tuner` when it tunes skills, else the first bot that does."""
        bot = self.bots.get("skill-tuner")
        if bot is not None and bot.tunes_skills:
            return bot
        return next((b for b in self.bots.values() if b.tunes_skills), None)

    def _prompt_tuner_bot(self) -> Bot | None:
        """The bot PromptTuner speaks as: `prompt-tuner` when it tunes prompts, else the first bot that does."""
        bot = self.bots.get("prompt-tuner")
        if bot is not None and bot.tunes_prompts:
            return bot
        return next((b for b in self.bots.values() if b.tunes_prompts), None)

    def _dream_plain_model(self) -> tuple[Provider, str | None] | None:
        roles = self.model_roles()
        choice = roles.dream
        if choice is None or self.provider_store is None:
            self._tuner_gen = None
            return None
        try:
            e = check_choice(self.provider_store, choice, "text", ROLE_LABELS["dream"])
        except ProviderStoreError:
            return None
        key = hashlib.sha256(e.key.encode()).hexdigest() if e.key else ""
        m = e.model(choice.model)
        sig = (choice.provider, choice.model, e.kind, e.base_url, self.provider_store.key_ref(e.id), key, e.no_key,
               m is not None and m.reasoning)
        if self._tuner_gen is None or self._tuner_gen[0] != sig:
            extras = {k: v for k, v in dream_extras(e.kind, m).items() if k != "response_format"}
            try:
                provider = make_provider(self.provider_store, e, choice.model, timeout=DREAM_TIMEOUT_S, extras=extras)
            except ProviderStoreError:
                return None
            self._tuner_gen = (sig, provider)
        return self._tuner_gen[1], choice.model

    def _tuner_model_for(self, bot: Bot | None) -> tuple[Provider, str | None] | None:
        if bot is None:
            return None
        own = (self.bot_models or {}).get(bot.id)
        if own is not None:
            try:
                check_choice(self.provider_store, own, "text", f"{bot.name}'s model")
            except ProviderStoreError:
                return None
            provider, model = self._model_for(bot)
            return (provider, model) if model is not None else None
        return self._dream_plain_model()

    def _tuner_model(self) -> tuple[Provider, str | None] | None:
        """SkillTuner's model: its own (Edit bot) when one is set, else the dreaming model; never the chat model."""
        return self._tuner_model_for(self._tuner_bot())

    def _prompt_tuner_model(self) -> tuple[Provider, str | None] | None:
        """PromptTuner's model: its own (Edit bot) when one is set, else the dreaming model; never the chat model."""
        return self._tuner_model_for(self._prompt_tuner_bot())

    def _tuner_clean(self, text: str) -> bool:
        """The exclusion check dreaming uses (`Dreamer._read`): False for a text that may not leave the computer.
        With no profile the pass ends (`Interrupted`, as `Dreamer._read` does) rather than every message being
        counted as refused and read past."""
        if self.profile is None:
            raise Interrupted()
        try:
            self.profile.graph.require_clean(text, SHARED)
        except ExclusionError:
            return False
        return True

    def _summary_entry(self, roles: ModelRoles) -> Any:
        """The provider entry the summary model runs on, or None when none is chosen or it is gone."""
        if roles.summary is None or self.provider_store is None:
            return None
        try:
            return self.provider_store.get(roles.summary.provider)
        except ProviderStoreError:
            return None

    def _summary_saved(self) -> Any:
        """The summary model as saved on its provider, looked up fresh (a rebind is followed), or None."""
        ctx = self.summary_context
        if ctx is None or ctx.entry is None or self.provider_store is None:
            return None
        try:
            return self.provider_store.get(ctx.entry.id).model(ctx.model)
        except ProviderStoreError:
            return None

    def _summary_key(self) -> str | None:
        ctx = self.summary_context
        entry = ctx.entry if ctx is not None else None
        secret = self.provider_store.secret(entry.id) if entry is not None and self.provider_store is not None else None
        return secret.reveal() if secret is not None else None

    def _flag_overrun(self, where: str, o: Any, conv_id: str, session_id: str) -> None:
        """Tell the summary context, and flag the exchange once when the summary model is local and the chat is one-to-one."""
        ctx = self.summary_context
        if ctx is None:
            return
        ctx.record_overrun(where, o, conv_id)
        entry = ctx.entry
        if entry is not None and entry.local() and conv_id and self.conversations is not None:
            self.conversations.mark_overrun(conv_id, session_id)

    def phone_upkeep(self) -> None:
        """The minute's upkeep: sign out phones unused for 90 days (one `expired` entry each), then write the file
        when it is behind (a failed write before) or a last-seen time is due. Raises when the write fails."""
        for pid in self.phones.expire():
            self.ledger.append(Kind.phones, "", "", event="expired", id=pid)
        self.phones.flush()

    def _tailscale_changed(self, st: TailscaleState) -> None:
        """A pairing code names the phone address: once serve is not on, the code is void."""
        if st.state != "on" and self.pairing is not None:
            self.pairing.void()

    def _compaction_overrun(self, bot_id: str, session_id: str, o: Any) -> None:
        session = self.sessions.get(session_id)
        conv_id = session.conversation_id if session is not None and not session.room_id else None
        self._flag_overrun("task", o, conv_id or "", session_id)

    async def close_summary_context(self) -> None:
        if self.summary_context is not None:
            await self.summary_context.aclose()

    def start_summary_measure(self) -> None:
        """Measure the summary model's context in the background (`measure_summary_context`); one at a time. The task
        is kept in `summary_measure` and cancelled at shutdown (`stop_summary_measure`)."""
        if self._measure_closed or (self.summary_measure is not None and not self.summary_measure.done()):
            return
        self._measuring = None
        try:
            task = asyncio.get_running_loop().create_task(self.measure_summary_context())
        except RuntimeError:  # no loop to run it on
            return
        self.summary_measure = task
        task.add_done_callback(self._summary_measure_done)

    def _summary_measure_done(self, task: Any) -> None:
        """A summary model chosen while another was being measured was skipped (one at a time): measure it now."""
        if task.cancelled() or self._measure_closed or self._measuring is None:
            return
        choice = self.model_roles().summary
        if choice is not None and (choice.provider, choice.model) != self._measuring:
            self.start_summary_measure()

    async def stop_summary_measure(self) -> None:
        self._measure_closed = True
        task = self.summary_measure
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def measure_summary_context(self) -> None:
        """A local summary model enabled before the capability test measured contexts has none saved: measure it now
        (`probe.measure_context`) and save `context_length` and `context_source` on that one model. Nothing for a
        hosted provider or a model whose context has a source. Never raises (but a cancel)."""
        try:
            await self._measure_summary_context()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - a failed measurement leaves the model as it was
            logging.getLogger(__name__).warning("summary context measurement failed: %s", type(e).__name__)

    async def _measure_summary_context(self) -> None:
        choice, store = self.model_roles().summary, self.provider_store
        if choice is None or store is None:
            return
        try:
            e = store.get(choice.provider)
        except ProviderStoreError:
            return
        model = e.model(choice.model)
        if not e.local() or model is None or model.context_source or (e.id, e.base_url, model.id) in self.summary_misses:
            return
        self._measuring = (e.id, model.id)
        secret = store.secret(e.id)
        base_url, raw_key = e.base_url, secret.reveal() if secret else None
        http = OpenRouterHttp(secret, base_url=base_url, timeout=CONTEXT_TIMEOUT, transport=self.probes.transport)
        reader = lmstudio.new_client()

        async def read_loaded(model_id: str) -> int | None:
            return await local_context.loaded_context(base_url, raw_key, model_id, reader)
        try:
            n, source, _ = await measure_context(http, model.id, read_loaded)
        finally:
            await http.aclose()
            await reader.aclose()
        try:
            cur = store.get(e.id)
        except ProviderStoreError:
            return
        now = store.secret(e.id)
        if (cur.base_url, now.reveal() if now else None) != (base_url, raw_key):  # what was learned is about the old one
            return
        saved = cur.model(model.id)
        if saved is None:  # no longer enabled: never bring it back
            return
        if n is None:  # not again this run: the next start tries again
            self.summary_misses.add((e.id, base_url, model.id))
        else:
            fixed = replace(saved, context_length=n, context_source=source)
            store.set_models(e.id, [fixed if m.id == saved.id else m for m in cur.models])
        self.ledger.append(Kind.settings, "", "", event="summary_context", model=model.id, context=n, source=source)

    def _tuner_client(self) -> Any:
        """The CaseMark connector's client: no proxy from the environment, no redirect followed; closed at shutdown."""
        if self._tuner_http is None:
            self._tuner_http = casemark_client()
        return self._tuner_http

    def _github_client(self) -> Any:
        """The GitHub connector's client: no proxy from the environment, no redirect followed; closed at shutdown."""
        if self._github_http is None:
            self._github_http = github_client()
        return self._github_http

    def start_repo_read(self, entry: RepoEntry) -> None:
        """Read one repository now, in the background: the owner asked, so it runs whether or not the computer is idle.
        The task is kept here and cancelled at shutdown. A failure is shown with the repository, never raised."""
        if self.github is None or entry.id in self.github.reading:
            return
        self.github.reading.add(entry.id)  # at once, so a second ask sees it before the task has started
        task = asyncio.create_task(self._read_repo(entry))
        self.repo_tasks.add(task)
        task.add_done_callback(self.repo_tasks.discard)

    async def _read_repo(self, entry: RepoEntry) -> None:
        gh = self.github
        event: dict[str, Any] = {"id": entry.id}
        try:
            got = await gh.read_repo(entry)
            event |= {"skills": len(got.skills), "skipped": got.skipped,
                      "from": "index" if got.index and not got.one_by_one else "one_by_one",
                      "error": "", "commit": got.commit[:12]}
            if gh.changed:
                self.tuner_state.reset_github()  # a changed list makes every need due again for GitHub
                gh.changed = False
        except asyncio.CancelledError:
            raise
        except SourceError as e:
            event["error"] = e.kind
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning("repository read failed: %s", type(e).__name__)
            if gh.listed(entry.id):
                gh.errors[entry.id] = "provider"
            event["error"] = "provider"
        finally:
            gh.reading.discard(entry.id)
        self.ledger.append(Kind.skilltuner, "", "", event="repo_read", **event)

    async def close_tuner(self) -> None:
        tasks = list(self.repo_tasks)
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self._github_http is not None:
            await self._github_http.aclose()
            self._github_http = None
        if self._tuner_http is not None:
            await self._tuner_http.aclose()
            self._tuner_http = None

    def _dream_conversations(self) -> list[Conversation]:
        """The one-to-one conversations dreaming may read."""
        return [c for c in self.conversations.all() if c.kind == "bot"] if self.conversations is not None else []

    def sees_images(self, bot: Bot) -> bool | None:
        """Whether the model a task of `bot` runs on takes pictures: its own model when `_model_for` would use it,
        else the chat model. None when the provider does not say (or the model is not known). Logs nothing."""
        store = self.provider_store
        if store is None:
            return None
        choice = self.bot_models.get(bot.id) if self.bot_models else None
        if choice is not None:
            try:
                e = check_choice(store, choice, "text", f"{bot.name}'s model")
            except ProviderStoreError:
                pass  # the task runs on the chat model
            else:
                m = e.model(choice.model)
                return m.image_input if m is not None else None
        chat = self.model_roles().chat
        e = store.entries.get(chat.provider) if chat is not None else None
        m = e.model(chat.model) if e is not None else None
        return m.image_input if m is not None else None

    def sent_uploads(self) -> set[str]:
        """The id of every chat upload some conversation's exchange names; these are never swept or deleted."""
        if self.conversations is None:
            return set()
        return {f.get("id", "") for c in self.conversations.all() for ex in c.exchanges for f in ex.files}

    def upload_in_use(self, upload_id: str) -> bool:
        """A send holds the upload, or some conversation names it. Read with `uploads_lock` held."""
        return self.sending_uploads.get(upload_id, 0) > 0 or upload_id in self.sent_uploads()

    def claim_uploads(self, ids: list[str]) -> None:
        """A send carries these (each once): DELETE and the sweep leave them until `release_uploads`."""
        with self.uploads_lock:
            self.sending_uploads.update(ids)

    def release_uploads(self, ids: list[str]) -> None:
        with self.uploads_lock:
            for i in ids:
                self.sending_uploads[i] -= 1
                if self.sending_uploads[i] <= 0:
                    del self.sending_uploads[i]

    def busy(self) -> bool:
        """Something is under way that dreaming waits for: a task, room turn or routine run (each has a session),
        a task still writing its exchange after its session ended, a room turn waiting for the floor, an import, a
        delegation, or extraction work in the queue."""
        if any(s.state not in _ENDED for s in self.sessions.values()):
            return True
        if any(not t.done() for t in self.tasks.values()):
            return True
        if self.rooms is not None and self.rooms.turns_running():
            return True
        if self.importer is not None and self.importer.running() is not None:
            return True
        if self.delegator is not None and self.delegator.runner.live:
            return True
        return self.extract_queue is not None and bool(self.extract_queue.pending())

    @property
    def bound(self) -> bool:
        return self.provider.kind != "unbound"

    def _provider_kind(self, provider_id: str) -> str | None:
        e = self.provider_store.entries.get(provider_id) if self.provider_store else None
        return e.kind if e else None

    def _image_key_ref(self) -> str | None:
        """The image tool's key: its provider's, from providers.json."""
        if self.images is None or self.provider_store is None or self.images.config.provider not in self.provider_store.entries:
            return None
        return self.provider_store.key_ref(self.images.config.provider)

    def _sonos_addresses(self) -> set[str]:
        """The addresses of the Sonos speakers last found, while Sonos is on: a Wi-Fi speaker at one of them is marked
        "Also in Sonos"."""
        if self.sonos is None or not self.sonos.settings.enabled:
            return set()
        return {r.ip for r in self.sonos.rooms}

    def _speech_key_ref(self) -> str | None:
        """Reading aloud's key: its provider's, from providers.json."""
        if (self.speech is None or self.provider_store is None or self.speech.config.provider == LOCAL_SPEECH
                or self.speech.config.provider not in self.provider_store.entries):  # `kokoro` is reserved: never an entry
            return None
        return self.provider_store.key_ref(self.speech.config.provider)

    def model_roles(self) -> ModelRoles:
        return ModelRoles.load(self.config.vault_root) or roles_from_config(self.config)

    def set_roles(self, roles: ModelRoles) -> None:
        """Check, bind and save the model roles, with every side effect a Settings save has.

        Raises ProviderStoreError, with nothing changed, when a role cannot run."""
        cur = self.model_roles()
        dream_provider(self.provider_store, roles)  # the dream model is checked, never bound into the harness
        self.apply_models(roles)
        roles.save(self.config.vault_root)
        self.start_summary_measure()  # a local summary model with no context saved is tested in the background
        if roles.dream != cur.dream and self.dreamer is not None:  # a new dreaming model (or none) deserves a fresh try
            self.dreamer.reset_attempts()
        self.ledger.append(Kind.settings, "", "", event="models", **{k: v for k, v in roles.to_dict().items()})

    def apply_models(self, roles: ModelRoles) -> None:
        """Run on the providers and scorer Settings chose; raises ProviderStoreError and changes nothing when
        a choice cannot run (a model not enabled, a provider with no key...)."""
        b = build_models(self.provider_store, roles)
        c = self.config
        c.provider_kind, c.key_ref, c.model = b.provider.kind, b.key_ref, b.chat.model
        c.summary_model = b.summary.model
        c.scorer_kind = roles.scorer or c.scorer_kind
        c.decision_model = b.decision.model if b.decision else c.decision_model
        self.summary_provider, self.openrouter_ref = b.summary_provider, b.openrouter_ref
        if self.summary_context is not None:
            self.summary_context.rebind(self._summary_entry(roles), c.summary_model)
        self.rebind(b.provider, b.scorer)

    def bind_saved_key(self) -> bool:
        """While unbound, try to run on the keys kept in providers.json: the saved model choices, else the
        defaults. A key saved on a provider must bind without a key in the environment or a saved
        harness.json. Says whether the harness is bound; a choice that cannot run leaves it unbound."""
        if not self.bound:
            try:
                self.apply_models(self.model_roles())
            except ProviderStoreError:
                return False
        return True

    def rebind(self, provider: Provider, scorer: Scorer | None) -> None:
        """Swap provider and scorer and rebuild everything that holds them.
        Bots, sessions, approvals, ledger, memory, the cache, the pause
        controller (a paused session keeps its event), rooms, fit
        suggestions, pending promotions, the profile and the extraction
        queue stay; the profile's router moves to the new provider. The
        ToolRunner stays too: the MCP registry and the music service hold it
        and register into it, so a new one would silently drop their tools;
        the tools built here re-register onto it against the rebuilt services."""
        self.provider, self.scorer = provider, scorer
        self._bot_providers.clear()  # a cached bot provider holds the key it was built with
        self._dream_gen = None  # and so does the dreaming client: a key replaced in the environment arrives here
        rooms, fits, pending = self.rooms.rooms, (self.fit._suggestions if self.fit else {}), self.recall.pending
        room_tasks = self.rooms._tasks  # turns still running on the old service stay visible to busy()
        interviews, interview_bots = self.interviews.interviews, self.interviews._bots
        if self.importer is not None:
            self.importer.stop_all("provider rebound")
        for name in ("router", "fit", "supervisor", "compactor", "loop", "recall", "ingestor", "importer", "interviews", "rooms", "orchestrator"):
            setattr(self, name, None)
        self.__post_init__()
        if self.profile is not None:  # the routing call goes through the provider just bound
            self.profile.router.provider = self.summary_provider or self.provider
        store = self.memory.store
        if hasattr(store, "rebind_key"):
            store.rebind_key(self.openrouter_ref or self.config.key_ref)
        self._rewarm_after_bind()
        self.rooms.rooms, self.recall.pending = rooms, pending
        self.rooms._tasks = room_tasks
        self.interviews.interviews, self.interviews._bots = interviews, interview_bots
        if self.fit:
            self.fit._suggestions = fits

    def _rewarm_after_bind(self) -> None:
        """A Hindsight store starts only in warmup, which skipped when no key was bound at
        start. Binding one now runs it again, as a background task on the running loop
        (Settings calls rebind from the loop; with no loop there is nothing to schedule on)."""
        w = self.warmup
        if w is None or not hasattr(self.memory.store, "start") or not self.bound or w.state not in ("skipped", "failed"):
            return
        try:
            task = asyncio.get_running_loop().create_task(w.run())
        except RuntimeError:
            return
        self._warm_tasks.add(task)  # a reference, or the task can be collected mid-run
        task.add_done_callback(self._warm_tasks.discard)

    def recent_exchange(self, bot_id: str) -> str:
        """The bot's latest finished exchange in its current conversation, so a new room can start with it.
        Only while it is fresh: begun within ZEN_ROUTE_CONTEXT_MINUTES (default 30), with no message routed to a room since
        (a saved routed exchange counts as well as the in-memory time, so the rule survives a restart)."""
        bot = self.bots.get(bot_id)
        conv = self.conversations.current(bot_id)
        exchanges = conv.exchanges if conv else []
        last_routed = max((i for i, e in enumerate(exchanges) if e.outcome == "routed"), default=-1)
        done = [e for e in exchanges[last_routed + 1:] if e.outcome in ("done", "cut_short") and e.reply]
        if bot is None or not done:
            return ""
        ex = done[-1]
        at = datetime.fromisoformat(ex.at)
        if datetime.now(timezone.utc) - at > _route_window():
            return ""
        if self._last_routed_at is not None and self._last_routed_at > at:
            return ""
        marker = cut_short_marker(ex.stop_note) if ex.outcome == "cut_short" else ""
        return f"User: {ex.user[:500]}\n{bot.name}: {ex.reply[:1500]}{marker}"

    def recent_files(self, bot_id: str) -> list[str]:
        """Every file in the bot's current conversation from the last ZEN_ROUTE_CONTEXT_MINUTES, whatever was routed
        in between: the files the user sent and the ones the bot attached, oldest first, each path once, as
        `Attached:` lines. A room the next message goes to gets them, so its bots can work with the files."""
        conv = self.conversations.current(bot_id)
        if conv is None:
            return []
        since = datetime.now(timezone.utc) - _route_window()
        vault = self.config.vault_root.resolve()
        lines: list[str] = []
        seen: set[str] = set()
        for ex in conv.exchanges:
            try:
                if datetime.fromisoformat(ex.at) < since:
                    continue
            except ValueError:
                continue
            named = [(f.get("name", ""), f.get("path", "")) for f in ex.files]
            for a in ex.attachments:
                path = Path(a.get("path", ""))
                try:  # a file in the vault by its vault path, as the user's own files are named
                    shown = path.resolve().relative_to(vault).as_posix()
                except (OSError, ValueError):
                    shown = str(path)
                named.append((a.get("title", ""), shown if a.get("path") else ""))
            for name, path in named:
                if path and path not in seen:
                    seen.add(path)
                    lines.append(chat_turn.attached(name, path))
        return lines

    def settings(self) -> dict[str, Any]:
        c = self.config
        return {
            "provider": self.provider.kind, "model": c.model, "scorer": self.scorer.kind if self.scorer else None,
            "decision_model": c.decision_model, "key_set": self.bound, "openrouter_key": self.has_openrouter_key(),
            "provider_kinds": providers.kinds(), "scorer_kinds": scorers.kinds(), "memory": self.memory.kind if self.memory else None,
            "owner": self.owner(),
            "media_trusted_hosts": list(self.media.hosts) if self.media else [],
        }

    def has_openrouter_key(self) -> bool:
        """Whether any OpenRouter provider in providers.json has a key that resolves (the first-start screen asks otherwise)."""
        store = self.provider_store
        if store is None:
            return False
        for e in store.entries.values():
            if e.kind == "openrouter" and (secret := store.secret(e.id)) is not None and secret.reveal():
                return True
        return False

    def _design_folder(self, bot: Bot, conv: Any, brief: str, session_id: str) -> str:
        """The slug of this studio conversation's own design folder. The harness picks it, not the bot, so two
        designs with the same name never share a folder: an older conversation keeps the folder of its newest
        design, a new one gets a fresh folder made now. Empty when none can be made (the ledger says why)."""
        if conv.design_folder:
            return conv.design_folder
        slug = next((rev[0] for ex in reversed(conv.exchanges) for a in reversed(ex.attachments)
                     if (rev := design_studio.revision_of(self.config.vault_root, Path(a["path"])))), "")
        if not slug:
            try:
                slug = design_studio.fresh_folder(self.config.vault_root, brief)
            except (OSError, design_studio.SnapshotRefused) as e:
                why = str(e) if isinstance(e, design_studio.SnapshotRefused) else "the folder cannot be made"
                self.ledger.append(Kind.error, bot.id, session_id, where="design_folder", error=why,
                                   action="running without a design folder")
                return ""
        self.conversations.set_design_folder(conv.id, slug)
        return slug

    def attach(self, session_id: str, path: str, title: str) -> str:
        """`attach_file` from a one-to-one task: the file joins the task's exchange when it ends. A room
        turn's attachments are the room's (RoomService); a routine has no conversation to show them in."""
        session = self.sessions.get(session_id)
        if session is None or not session.conversation_id or session.room_id:
            return "attach_file works only in a conversation or a room turn."
        if session_id in self.part_turns and self._in_designs(path):
            return studio_helpers.ATTACH_REFUSED  # the live file would be attached; the apply attaches the copy
        conv = self.conversations.get(session.conversation_id)
        target = self.attach_target(session.bot_id, path, folder=conv.design_folder if conv else "", site_now=False)
        if isinstance(target, str):
            return target
        att = Attachment(uuid4().hex[:10], title or Path(path).name, str(target))  # the file's own name, not its numbered copy's
        self.task_attachments.setdefault(session_id, []).append(att)
        msg = f"Attached {att.title!r}; it will show under your reply."
        rev = design_studio.revision_of(self.config.vault_root, target)
        if rev:  # a studio bot's design: say which pictures stayed as written
            notes = design_studio.embed_notes(self.config.vault_root, self.config.vault_root / "designs" / rev[0] / rev[2], fonts=self.config.design_fonts_dir)
            if notes:
                msg += " Not embedded: " + "; ".join(notes) + "."
        return msg

    def _studio_session(self, session_id: str) -> tuple[Any, str] | None:
        """(conversation, design folder slug) for a one-to-one task of a studio bot in a conversation it owns
        that has a design folder; None for a room turn, a routine or anything else."""
        session = self.sessions.get(session_id)
        if session is None or session.room_id or not session.conversation_id:
            return None
        bot = self.bots.get(session.bot_id)
        conv = self.conversations.get(session.conversation_id)
        if bot is None or not bot.studio or conv is None or conv.owner != bot.id or not conv.design_folder:
            return None
        return conv, conv.design_folder

    def _design_add_image_tool(self, path: str, name: str = "") -> str | Awaitable[str]:
        from .tools import current_call
        session_id = current_call.get()[1]
        if urlsplit(path.strip()).scheme in ("http", "https"):
            return self.design_add_image_url(session_id, path.strip(), name)
        return self.design_add_image(session_id, path, name)

    def _design_target(self, session_id: str) -> tuple[Path, bool] | str:
        """The design folder `design_add_image` writes into for this session, and whether the caller is a helper;
        or the refusal."""
        found = self._studio_session(session_id)
        turn = self._part_turn(session_id, "images")
        if found is None and turn is None:
            return "design_add_image works only in a design conversation."
        folder = studio_helpers.design_dir(self.config.vault_root, found[1] if found is not None else turn.slug)
        if folder is None:
            return "Not added: the design folder is not a plain folder."
        return folder, found is None

    @staticmethod
    def _added(ref: str, helper: bool) -> str:
        if helper:  # a helper does not write the page: it places the picture
            return f"Added as {ref}. Place it with design_set_image, path \"{ref}\"."
        return f"Added as {ref}. Reference it as <img src=\"{ref}\"> (keep the quotes); do not write it as data: text."

    def design_add_image(self, session_id: str, path: str, name: str = "") -> str:
        """`design_add_image`: copy a picture the studio bot (or an image helper) may read into the design's
        `images/` folder."""
        target = self._design_target(session_id)
        if isinstance(target, str):
            return target
        source = self.attachable(path)
        if isinstance(source, str):
            return source
        try:
            return self._added(design_images.add(target[0], source, name), target[1])
        except design_images.ImageRefused as e:
            return f"Not added: {e}."

    async def design_add_image_url(self, session_id: str, url: str, name: str = "") -> str:
        """`design_add_image` given an address: download a picture from a trusted media host (Pexels, the museum
        hosts, ZEN_MEDIA_TRUSTED_HOSTS) through the media proxy's guarded fetch into the design's `images/`
        folder. The same picture twice is the same file."""
        target = self._design_target(session_id)
        if isinstance(target, str):
            return target
        if self.media is None:
            return "Not added: pictures cannot be downloaded here."
        try:
            data, _ = await self.media.picture(url, design_images.PICTURE_MAX_BYTES)
        except MediaRefused as e:
            if e.status == 413:
                return (f"Not added: larger than {design_images.PICTURE_MAX_BYTES / 1_000_000:g} MB. "
                        "Ask for a smaller size of it (for Pexels, its src.large or src.medium address).")
            return f"Not added: {e}."
        try:
            ref = design_images.write_out(target[0], data, name or PurePosixPath(urlsplit(url).path).name)
        except design_images.ImageRefused as e:
            return f"Not added: {e}."
        return self._added(ref, target[1])

    def _part_turn(self, session_id: str, kind: str) -> PartTurn | None:
        """The helper's turn this session is, when it places `kind` ("text" or "images")."""
        turn = self.part_turns.get(session_id)
        return turn if turn is not None and turn.kind == kind else None

    def _in_designs(self, path: str) -> bool:
        """True when `path`, read as any tool might (the vault's `designs/...`, the working folder, absolute),
        resolves inside `<vault>/designs/`."""
        designs = self.config.vault_root.resolve() / "designs"
        p = Path(path).expanduser()
        for c in ([p] if p.is_absolute() else [self.config.vault_root / p, self.tools.cwd / p]):
            try:
                if c.resolve().is_relative_to(designs):
                    return True
            except (OSError, RuntimeError):
                return True  # cannot tell: treat it as the design
        return False

    def _design_set_text_tool(self, id: str, text: str) -> str:  # noqa: A002 - the name the model sees
        from .tools import current_call
        return self.design_set_text(current_call.get()[1], id, text)

    def _design_set_image_tool(self, id: str, path: str, alt: str = "") -> str:  # noqa: A002
        from .tools import current_call
        return self.design_set_image(current_call.get()[1], id, path, alt)

    def _on_sheet(self, turn: PartTurn, slot_id: str) -> str:
        """The refusal for an id that is not on the turn's worksheet; empty when it is."""
        if slot_id in turn.sheet:
            return ""
        shown = " ".join(str(slot_id).split())[:64]
        return f"Not set: [{shown}] is not on your list."

    def design_set_text(self, session_id: str, slot_id: str, text: str) -> str:
        """`design_set_text`: hold a new text for one text slot on this helper turn's worksheet."""
        turn = self._part_turn(session_id, "text")
        if turn is None:
            return "design_set_text works only when you are helping with a design's text."
        if refused := self._on_sheet(turn, slot_id):
            return refused
        try:
            clean = design_parts.check_text(text)
        except design_parts.PartRefused as e:
            return f"Not set: {e}."
        turn.changes[slot_id] = design_parts.Change(text=clean)
        session = self.sessions.get(session_id)
        self.ledger.append(Kind.design_part, session.bot_id if session else "", session_id, event="set_text",
                           id=slot_id, chars=len(clean), version=turn.version)
        return f"Set [{slot_id}]."

    def design_set_image(self, session_id: str, slot_id: str, path: str, alt: str = "") -> str:
        """`design_set_image`: hold a new picture (and alt) for one picture slot on this helper turn's worksheet.
        A picture outside the design's `images/` folder is copied in, as `design_add_image` does."""
        turn = self._part_turn(session_id, "images")
        if turn is None:
            return "design_set_image works only when you are helping with a design's pictures."
        if refused := self._on_sheet(turn, slot_id):
            return refused
        new_alt = None
        if alt.strip():
            try:
                new_alt = design_parts.check_text(alt)
            except design_parts.PartRefused as e:
                return f"Not set: the alt text: {e}."
        folder = studio_helpers.design_dir(self.config.vault_root, turn.slug)
        if folder is None:
            return "Not set: the design folder is not a plain folder."
        if not Path(path).is_absolute() and Path(path).parts[:1] == ("designs",):
            path = str(self.config.vault_root / path)  # designs live in the vault, not the working folder
        elif not Path(path).is_absolute() and Path(path).parts[:1] == (design_images.IMAGES,):
            path = str(folder / path)  # `images/<name>`, as design_add_image answers: this design's pictures
        source = self.attachable(path)
        if isinstance(source, str):
            if "outside the folders" in source:
                return "Not set: that picture is outside the folders you may read."
            return f"Not set: {source.removeprefix('Refused: ').rstrip('.')}."
        # the file the page's source already names for this slot (an older `data:` picture names none: setting
        # the file `prepare` wrote it out to is a real change, and the kept source still holds the picture)
        shown = turn.slots[slot_id].element.attrs.get("src", "")
        try:
            same = shown.startswith(design_images.IMAGES + "/") and os.path.samefile(source, folder / shown)
        except (OSError, ValueError):
            same = False
        if same:
            return ("Not set: that is the picture already there. Save your edit under a new name in images/ "
                    "and set that.")
        try:
            if source.parent == folder / design_images.IMAGES and design_images.NAME.fullmatch(source.name):
                ref = f"{design_images.IMAGES}/{source.name}"  # already the design's: used as it is
            else:
                ref = design_images.add(folder, source)
            size = len(design_images.load(folder, ref[len(design_images.IMAGES) + 1:])[1])
        except design_images.ImageRefused as e:
            return f"Not set: {e}."
        turn.changes[slot_id] = design_parts.Change(src=ref, alt=new_alt)
        session = self.sessions.get(session_id)
        self.ledger.append(Kind.design_part, session.bot_id if session else "", session_id, event="set_image",
                           id=slot_id, bytes=size, name=ref, version=turn.version)
        return f"Set [{slot_id}]."

    def start_helper(self, helper: Bot, owner: Bot, conv: Any, task: str, comments: list[dict[str, str]],
                     addendum: str, protected: dict[str, Any] | None = None, answers_to: str = "",
                     page: str | None = None) -> Session | None:
        """Run `helper` on one page (`page`, else the entry page) of the newest site version of the owner's
        conversation `conv`: it reads a worksheet of the
        slots it may change (the commented ones, or all of its kind) and places changes with the design tools;
        the harness applies them when the task ends well. None when there is no worksheet for this helper
        (the caller then gives the task to the owner). `addendum` is the comment block, or empty; it is all the
        exchange keeps, so the worksheet and the rules reach this task only, never a later turn's history.
        `protected` is a confirmed scope change, carried as for the owner."""
        found = studio_helpers.prepare(self.config.vault_root, conv, helper.places, comments, page)
        if found is None:
            return None
        turn, sheet = found
        return self.start_task(helper, task, conversation_id=conv.id, owner=owner, comments=comments,
                               addendum=addendum, brief=f"{sheet}\n\n{studio_helpers.RULES}", part=turn,
                               protected=protected, answers_to=answers_to)

    def _apply_part(self, bot: Bot, session: Session, turn: PartTurn | None) -> tuple[str, dict[str, Any] | None]:
        """At a helper turn's end: apply what it placed when the task ended well. Returns the sentence the
        reply gets when the changes were not applied, and, when they were, the `apply` entry still to write (with
        `att`, the page copy's attachment id): its site version is the one the task's end takes from that copy
        (`take_site_version`). Never raises, so the exchange is always finished."""
        if turn is None:
            self.ledger.append(Kind.design_part, bot.id, session.id, event="apply", refused="no turn state")
            return "", None
        if session.cut_short:  # a partial turn's changes may be half of an edit: none of them is applied
            self.ledger.append(Kind.design_part, bot.id, session.id, event="apply", ids=sorted(turn.changes),
                               version=turn.version, page=turn.page, site_version=turn.version, refused="cut short")
            return CUT_SHORT_DESIGN, None
        if session.state != SessionState.done or not turn.changes:
            return "", None  # a task that failed, was stopped or placed nothing writes nothing
        ids = sorted(turn.changes)
        try:
            done = studio_helpers.apply(self.config.vault_root, turn)
        except Exception as e:  # noqa: BLE001 - the exchange must still be finished
            self.ledger.append(Kind.error, bot.id, session.id, where="design_part", error=type(e).__name__)
            done = studio_helpers.Applied(None, "error", "My changes were not applied: something went wrong.")
        if done.copy is None:
            extra = {"kept_before": True} if done.kept_before else {}
            self.ledger.append(Kind.design_part, bot.id, session.id, event="apply", ids=ids, version=turn.version,
                               page=turn.page, site_version=turn.version, refused=done.refused, **extra)
            return done.sentence, None
        rev = design_studio.revision_of(self.config.vault_root, done.copy)
        try:
            size = done.copy.stat().st_size
        except OSError:
            size = 0
        att = Attachment(uuid4().hex[:10], turn.name, str(done.copy))
        self.task_attachments.setdefault(session.id, []).append(att)
        return "", {"att": att.id, "ids": ids, "bytes": size, "version": rev[1] if rev else 0, "name": turn.name,
                    "page": turn.page}

    def _log_apply(self, bot: Bot, session: Session, entry: dict[str, Any], attached: list[dict[str, Any]]) -> None:
        """The `apply` entry of a helper's change that was applied, with the site version its copy is shown in (0
        when no site version could be taken). Ids, sizes and names only, never the text."""
        att = entry.pop("att")
        site = next((a.get("version") for a in attached if a.get("site") and a.get("id") == att), 0)
        self.ledger.append(Kind.design_part, bot.id, session.id, event="apply", **entry, site_version=site)

    def _in_routine(self, session_id: str) -> bool:
        """A session with no conversation and no room (a routine), or one the harness does not know: nobody is
        there to approve or see a hand-off. The same sessions `attach` refuses, room turns aside."""
        session = self.sessions.get(session_id)
        return session is None or not (session.conversation_id or session.room_id)

    def _conversation_of(self, session_id: str) -> str:
        """What a session's hand-offs are counted against: its conversation or room, so two tasks in one
        conversation cannot both have a run going."""
        session = self.sessions.get(session_id)
        if session is None:
            return ""
        return (f"conversation:{session.conversation_id}" if session.conversation_id
                else f"room:{session.room_id}" if session.room_id else "")

    def reach(self) -> allowed_folders.Folders:
        """Where bots may reach now: the workspace (the shell's working folder) with Full Access, then the
        `files` server's folders, and the shipped skills read-only, so the shell check lets a bot read a skill's
        own files (`<vault>-skills/` stays private here: see `allowed_folders.skill_folders`). Read fresh, so a
        change on Settings > Allowed Folders applies at once."""
        f = allowed_folders.reachable(self.config.vault_root)
        f.full.insert(0, self.tools.cwd)
        shipped = Path(self.config.skills_dir).resolve()
        if shipped.is_dir() and shipped not in f.read_only:
            f.read_only.append(shipped)
        return f

    def attach_target(self, bot_id: str, path: str, folder: str = "", site_now: bool = True) -> Path | str:
        """The file `attach_file` attaches for this bot, in a one-to-one task or a room turn, or the refusal.
        A studio bot's relative `designs/...` path is the vault's, and its design is attached as a numbered copy.
        `folder` is the conversation's own design folder: a file in another design's folder is refused. With
        `site_now` (a room turn: nothing ends the attach in a conversation) a site version is taken at once; a
        conversation's task takes its one version when it ends (`take_site_version`)."""
        bot = self.bots.get(bot_id)
        studio = bot is not None and bot.studio
        if studio and not Path(path).is_absolute() and Path(path).parts[:1] == ("designs",):
            path = str(self.config.vault_root / path)  # designs live in the vault, not the working folder
        target = self.attachable(path)
        if isinstance(target, str) or not studio:
            return target
        if folder:
            try:
                parts = target.resolve().relative_to(self.config.vault_root.resolve() / "designs").parts
            except ValueError:
                parts = ()
            if parts and parts[0] != folder:
                return (f"Not attached: this conversation's design folder is designs/{folder}/, and designs/{parts[0]}/ "
                        f"belongs to another design. Write the file to designs/{folder}/{target.name}, then attach that.")
        # a page whose site could not be versioned is refused before any copy is made
        try:
            parts = target.resolve(strict=True).relative_to(self.config.vault_root.resolve() / "designs").parts
        except (OSError, ValueError):
            parts = ()
        if len(parts) == 2 and not parts[0].startswith(".") and Path(parts[1]).suffix.lower() in (".html", ".htm"):
            try:
                design_sites.check_site(self.config.vault_root, parts[0])
            except design_sites.SiteRefused as e:
                return f"Not attached: {e}."
        # a design is attached as its fixed copy or not at all: the live file would change under the revision
        try:
            copy = design_studio.snapshot(self.config.vault_root, target)
        except design_studio.SnapshotRefused as e:
            return f"Not attached: {e}."
        if copy is None:
            return target
        rev = design_studio.revision_of(self.config.vault_root, copy)
        if rev is not None and site_now:
            try:
                v = design_sites.snapshot_site(self.config.vault_root, rev[0], None, design_sites.BY_DESIGNER)
            except design_sites.SiteRefused as e:
                return f"Not attached: {e}."
            if v is not None:
                self.log_site_version(bot_id, "", v)
        return self.attachable(str(copy))

    def log_site_version(self, bot_id: str, session_id: str, v: design_sites.SiteVersion) -> None:
        """The ledger entry of a site version: counts and who made it, never a page name or text."""
        self.ledger.append(Kind.design_edit, bot_id, session_id, event="version", version=v.version,
                           changed=len(v.changed), added=len(v.added), removed=len(v.removed), by=v.by)

    def take_site_version(self, bot: Bot, session: Session, conv: Any, attached: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """When the task attached copies of the conversation's design, take one site version of the design folder
        and replace those copies with one site attachment opening on the last page attached. A site that is
        refused, or any other failure, leaves the attachments as they are. Never raises: it runs in a task's
        `finally` before the exchange is finished, which must always happen."""
        try:
            return self._take_site_version(bot, session, conv, attached)
        except Exception as e:  # noqa: BLE001 - the exchange must still be finished
            with suppress(Exception):
                self.ledger.append(Kind.error, bot.id, session.id, where="site_version", error=type(e).__name__)
            return attached

    def _take_site_version(self, bot: Bot, session: Session, conv: Any, attached: list[dict[str, Any]]) -> list[dict[str, Any]]:
        root = self.config.vault_root
        found = [(i, rev) for i, a in enumerate(attached) if (rev := design_studio.revision_of(root, Path(a["path"])))]
        if not found:
            return attached
        slug = conv.design_folder or found[0][1][0]
        mine = [(i, rev) for i, rev in found if rev[0] == slug and design_sites.PAGE.fullmatch(rev[2])]  # an old `.htm` name is no page of a site
        if not mine:
            return attached
        by = design_sites.BY_DESIGNER if bot.id == conv.owner else bot.id
        try:
            v = design_sites.snapshot_site(root, slug, conv, by)
            if v is not None:
                self.log_site_version(bot.id, session.id, v)
            else:
                hist = design_sites.history(root, slug, conv)
                v = hist[-1] if hist else None
        except design_sites.SiteRefused as e:
            self.ledger.append(Kind.error, bot.id, session.id, where="site_version", error=str(e))
            return attached
        if v is None:
            return attached
        first, last = mine[0], mine[-1]
        page = last[1][2] if last[1][2] in v.pages else v.entry
        copy = root / "designs" / slug / ".versions" / v.pages[page]
        site = {"id": attached[last[0]]["id"], "title": attached[first[0]]["title"], "path": str(copy),
                "version": v.version, "design": slug, "page": page, "site": True}
        drop = {i for i, _ in mine}
        out: list[dict[str, Any]] = []
        for i, a in enumerate(attached):
            if i == first[0]:
                out.append(site)
            elif i not in drop:
                out.append(a)
        return out

    def makes_images(self, bot_id: str) -> bool:
        """Whether `bot_id` may generate images: only a bot whose prompt file names the `image` group (PicassoBot)."""
        bot = self.bots.get(bot_id)
        return bot is not None and IMAGE_GROUP in bot.mcps

    def image_reference(self, path: str, limit: int) -> bytes | str:
        """A picture the image model is given to work from, read once: at most `limit` bytes of a file a bot may read
        (`attachable`), or the refusal. A relative path is the working folder's, else the vault's, since an
        `Attached:` line names an upload by its vault path."""
        try:
            p = Path(path).expanduser()
            if not p.is_absolute():
                here = self.tools.cwd / p
                p = here if here.exists() else self.config.vault_root / p
            target = self.attachable(str(p))
        except (OSError, RuntimeError):
            return f"Refused: {path} cannot be read."
        if isinstance(target, str):
            return target.replace("then attach it", "then give it again")
        try:
            with open(target, "rb") as f:
                return f.read(limit)
        except OSError:
            return f"Refused: {path} cannot be read."

    def room_images(self, bot: Bot, paths: list[str]) -> list[str]:
        """Load room-attached pictures (passed newest-first) as data URIs when `bot`'s model accepts vision input,
        returning up to `MAX_REFERENCES` valid images in chronological order."""
        if self.sees_images(bot) is not True or not paths:
            return []
        out: list[str] = []
        seen: set[str] = set()
        for path in paths[:16]:
            p = path.strip()
            if not p or p in seen:
                continue
            seen.add(p)
            raw = self.image_reference(p, chat_files.MAX_PICTURE + 1)
            if not isinstance(raw, bytes) or len(raw) > chat_files.MAX_PICTURE:
                continue
            mime = reference_type(raw[:16])
            if mime is None:
                continue
            out.append(f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}")
            if len(out) >= MAX_REFERENCES:
                break
        out.reverse()
        return out

    def attachable(self, path: str) -> Path | str:
        """`attach_file`'s check, for one-to-one tasks and rooms alike, and again when the file is served."""
        return workspace_file(self.tools.cwd, path, self.reach())

    def routed_file(self, path: str) -> Path | str:
        """The file an `Attached:` line ZenBot hands to a room names (`attachable`), or the refusal. A relative path
        is the vault's, else the working folder's."""
        p = Path(path)
        tries = [p] if p.is_absolute() else [self.config.vault_root / p, self.tools.cwd / p]
        for candidate in tries:
            try:
                target = self.attachable(str(candidate))
            except (OSError, RuntimeError) as e:  # an unreadable path is a refusal, not a failed message
                target = f"Cannot read {candidate}: {e}"
            if isinstance(target, Path):
                break
        return target

    def start_task(
        self, bot: Bot, task: str, *, conversation_id: str | None = None, in_conversation: bool = True,
        protected: dict[str, Any] | None = None, pinned_skills: list[str] | None = None,
        comments: list[dict[str, str]] | None = None, addendum: str = "",
        owner: Bot | None = None, part: PartTurn | None = None, brief: str = "", recall_query: str = "",
        answers_to: str = "", files: list[tuple[chat_files.Upload, bytes]] | None = None, looking: str = "",
    ) -> Session:
        """Run a task for a bot. `owner` is the conversation's owner when it is another bot: `bot` then acts
        in that conversation as a helper (no design folder or design system block, no turn note). It joins the bot's current conversation (or
        the one named) unless `in_conversation` is False (routines): its
        exchange is written now, pending, and completed with the outcome
        when the task ends. Raises KeyError for a named conversation that is
        not this bot's. `part` makes the task a helper's turn on the conversation's design (`start_helper`).
        `brief` is read after the addendum and pinned with it, but not kept with the exchange (a helper's
        worksheet and rules: a later turn must not replay them). `recall_query`, when given, is what memory recall
        searches instead of the task (the events routine's is the user's interests text). `files` are the uploads
        the user sent, read once by the route: `task` is the typed text, which the exchange keeps; the session's
        task adds one `Attached:` line per file, pinned as constraints, and the turn carries their text and
        pictures (never kept). `looking` is the one context line naming the page the design pane shows ("The user
        is looking at <page> of Version <n>."), for the studio bot's own task."""
        files = list(files or [])
        user_text = task
        vault = self.config.vault_root
        sees = self.sees_images(bot) if files else None
        file_lines = [chat_turn.attached_line(vault, up, sees) for up, _ in files]
        if file_lines:
            joined = "\n".join(file_lines)
            task = f"{task}\n\n{joined}" if task else joined
        # with no conversation there is no chat to show a best answer in, so no wrap-up turn at the step limit
        session = Session(bot_id=bot.id, task=task, pinned_skills=list(pinned_skills or []), wrap_up=in_conversation)
        conv = None
        helper = owner is not None and owner.id != bot.id
        if in_conversation:
            sent = [{"id": up.id, "name": up.name, "kind": up.kind, "path": chat_turn.relative(vault, up)}
                    for up, _ in files]
            conv, _ = self.conversations.begin((owner or bot).id, user_text, session_id=session.id, conv_id=conversation_id,
                                               comments=comments, addendum=addendum, bot=bot.id if helper else "",
                                               answers_to=answers_to, files=sent)
            session.conversation_id = conv.id
            session.conversation_owner = conv.owner
            if not helper and self.turn_notes is not None and self.turn_notes.config.enabled:
                session.note = conv.note  # what this bot's last task here found, made and left
        if conv is not None and not helper and conv.design_system:
            why = ""
            try:
                ds = design_systems.load(self.config.design_systems_dir, self.config.vault_root, conv.design_system)
                if conv.design_system_source and ds.source != conv.design_system_source:
                    # a bot can write <vault>/design-systems/<slug>/, replacing the shipped one the user picked
                    why = (f"changed from {conv.design_system_source} to {ds.source} since it was picked; "
                           "pick it again to use it")
                else:
                    session.design = design_systems.block(ds)
            except (KeyError, OSError, design_systems.DesignSystemError) as e:
                why = "no longer exists" if isinstance(e, KeyError) else str(e) if isinstance(e, design_systems.DesignSystemError) else "cannot be read"
            if why:
                # gone, no longer safe or replaced: the task runs without it, and the ledger says why (never a disk path)
                self.ledger.append(Kind.error, bot.id, session.id, where="design_system",
                                   error=f"design system {conv.design_system}: {why}", action="running without the design system")
        if conv is not None and not helper and bot.studio:
            folder = self._design_folder(bot, conv, task, session.id)
            if folder:  # first in the context, before any design system
                session.design = "\n\n".join(p for p in (design_studio.folder_block(folder), session.design) if p)
            if looking:
                session.design = "\n\n".join(p for p in (session.design, looking) if p)
        if addendum or brief:
            session.recall_query = task  # recall searches the user's words, not the comment block
        if recall_query:
            session.recall_query = recall_query
        self.sessions[session.id] = session
        if part is not None:
            self.part_turns[session.id] = part  # before the task runs: the design tools are offered by it

        async def _run() -> Session:
            try:
                history = None
                if conv is not None:
                    if self.compactor is not None:
                        cfg = self.compactor.config
                        with telemetry.span("conversation.fold"):
                            await self.conversations.fold_if_needed(
                                conv, self.compactor.generator, budget_chars=cfg.conversation_budget_chars, keep=cfg.conversation_keep,
                                on_overrun=lambda o: self._flag_overrun("fold", o, conv.id, session.id),
                                on_success=self.summary_context.record_success if self.summary_context else None)
                    history = conv.history(exclude=session.id)
                try:
                    # the bot reads the comments after the task; the pinned task stays the user's words alone, and
                    # the comment block's lines are pinned as constraints so a mid-task compaction cannot fold them away
                    pinned = protected or ({"task": task, "constraints": [ln for ln in addendum.splitlines() if ln.strip()]}
                                           if addendum else None)
                    if brief:
                        base = pinned or {"task": task, "constraints": []}
                        pinned = {**base, "constraints": [*base.get("constraints", []),
                                                          *(ln for ln in brief.splitlines() if ln.strip())]}
                    # the files' paths outlive a mid-task compaction: the pinned task carries them, else (a carried
                    # block of its own) they are pinned as constraints, like the comment lines
                    if file_lines and pinned is not None:
                        have = list(pinned.get("constraints", []))
                        in_task = set(str(pinned.get("task", "")).splitlines())
                        pinned = {**pinned, "constraints": [*have, *(ln for ln in file_lines
                                                                       if ln not in have and ln not in in_task)]}
                    told = "\n\n".join(p for p in (addendum, brief) if p)
                    turn = (await chat_turn.build(vault, files, sees=sees, convert=self.ingestor.converter.convert)
                            if files else chat_turn.Turn())
                    await self.loop.run(bot, f"{task}\n\n{told}" if told else task, session, history=history,
                                        protected=pinned, turn_extra=turn.told, images=turn.images,
                                        files=len(files))
                except asyncio.CancelledError:
                    if session.state not in _ENDED:  # cancelled before the loop could mark it
                        session.state = SessionState.stopped
                    raise
                except Exception as e:  # noqa: BLE001 - the loop records its own failures; this one is from before its guard
                    session.state, session.error = SessionState.failed, f"{type(e).__name__}: {e}"
                    self.ledger.append(Kind.error, bot.id, session.id, error=session.error)
                    return session
                # tier 3: the result is a session fact, no model call. Not for a closed bot: it reads untrusted listing text.
                # Nor a cut-short answer: it is partial
                if session.state == SessionState.done and session.result and not session.cut_short and not bot.closed:
                    self.cache.add(session.id, bot.id, session.result)
                return session
            finally:  # also on a stop that cancels the task, so the next message knows how this one ended
                if conv is not None and not helper and self.turn_notes is not None:
                    cid = conv.id
                    await self.turn_notes.write(bot, session, outcome=outcome_of(session), previous=session.note,
                                                save=lambda n: self.conversations.set_note(cid, n))
                turn = self.part_turns.pop(session.id, None)
                note, applied = self._apply_part(bot, session, turn) if part is not None else ("", None)
                attached: list[dict[str, Any]] = []
                if conv is not None:
                    # attached files stay with the exchange whatever the outcome: the files exist either way
                    attached = [{"id": a.id, "title": a.title, "path": a.path} for a in self.task_attachments.pop(session.id, [])]
                    attached = self.take_site_version(bot, session, conv, attached)
                if applied is not None:
                    self._log_apply(bot, session, applied, attached)
                if conv is not None:
                    outcome, reply, stop_note = _outcome(session)
                    if note:  # the helper's changes were refused: the user reads why under its reply
                        reply = f"{reply}\n\n{note}" if reply else note
                        if session.state == SessionState.done:
                            session.result = reply
                    self.conversations.finish(conv.id, session.id, outcome, reply, attachments=attached,
                                              stop_note=stop_note)

        link = telemetry.trace_link()  # now, while the starting request's span is still open

        async def run() -> Session:
            # the request that started this has returned: the run is its own transaction, in the same trace
            with telemetry.background_transaction("session.run", "task", link, bot_id=bot.id, session_id=session.id) as tx:
                s = await _run()
                tx.set_tag("state", str(s.state))
                tx.set_data("steps", s.steps)
                return s

        self.tasks[session.id] = asyncio.create_task(run())
        return session

    def scope_guard(self, session: Session) -> ScopeGuard:
        if session.id not in self.scope_guards:
            block = ProtectedBlock(**session.protected) if session.protected else ProtectedBlock(task=session.task)
            self.scope_guards[session.id] = ScopeGuard(self.scorer, self.ledger, block, on_confirm=lambda: self.router and self.router.bump_scope())
        return self.scope_guards[session.id]

    def stop(self, session_id: str) -> Session:
        session = self.sessions[session_id]
        session.stop_requested = True
        self.delegator.stop(session_id)  # a hand-off in flight is killed; the loop then sees stop_requested
        self.pause.release_for_stop(session_id)
        task = self.tasks.get(session_id)
        if task and not task.done() and session.state == SessionState.waiting_approval:
            task.cancel()
        return session

    def wrap_up(self, session_id: str) -> Session:
        """End a supervisor halt with the bot's best answer: the pause ends and the loop wraps the task up."""
        session = self.sessions[session_id]
        if not session.halted or not self.pause.is_paused(session_id) or session.wrap_up_requested:
            raise ValueError("This task is not paused for going in circles.")
        session.wrap_up_requested = True
        self.pause.resume(session_id, reason="wrap_up")
        return session


_ENDED = (SessionState.done, SessionState.failed, SessionState.stopped)
CUT_SHORT_DESIGN = "I stopped before finishing, so I did not change the design."


def _route_window() -> timedelta:
    """How far back ZenBot's chat goes with a message routed to a room: ZEN_ROUTE_CONTEXT_MINUTES, default 30."""
    try:
        minutes = float(os.environ.get("ZEN_ROUTE_CONTEXT_MINUTES", "30"))
    except ValueError:
        minutes = 30.0
    return timedelta(minutes=minutes)


def _outcome(session: Session) -> tuple[str, str, str]:
    """How a task ended, for its conversation exchange: (outcome, reply, stop_note)."""
    if session.state == SessionState.done:
        if session.cut_short:
            return "cut_short", session.result or "", session.cut_short
        return "done", session.result or "", ""
    if session.state == SessionState.failed:
        return "failed", session.error or "", ""
    return "stopped", "", ""


# -- request models -------------------------------------------------------


NARRATOR_NO_TASK = "The Narrator reads replies aloud; it does not take tasks."
TUNER_NO_TASK = "SkillTuner works only while ZenBot dreams and takes no task."
PROMPT_TUNER_NO_TASK = "PromptTuner works only while ZenBot dreams and takes no task."
MAX_PICTURES = 4
TOO_MANY_PICTURES = "At most 4 pictures a message."


class ScopeIn(BaseModel):
    text: str


class ScopeConfirmIn(BaseModel):
    task: str | None = None
    constraints: list[str] | None = None


class CacheFactIn(BaseModel):
    text: str
    entities: list[str] = []


class BotModelIn(BaseModel):
    provider: str
    model: str


class BotIn(BaseModel):
    name: str
    role: str
    instructions: str = ""
    skills: list[str] = []
    model: BotModelIn | None = None  # None: the harness's chat model
    mcps: list[str] = []  # MCP servers on every task; the rest are routed


class BotPatch(BaseModel):
    name: str | None = None
    role: str | None = None
    instructions: str | None = None
    skills: list[str] | None = None
    mcps: list[str] | None = None  # left out: unchanged
    model: BotModelIn | None = None  # sent as null: back to the harness's chat model; left out: unchanged


class ProtectedIn(BaseModel):
    task: str
    constraints: list[str] = []


class DesignCommentIn(BaseModel):
    attachment_id: str
    page: str = Field("", max_length=69)  # the page of the site version it is on; empty: the entry page
    element_id: str = Field("", max_length=120)
    selector: str = Field(min_length=1, max_length=300)
    tag: str = Field(min_length=1, max_length=40)
    text: str = Field("", max_length=160)
    note: str = Field(min_length=1, max_length=1000)


class TaskIn(BaseModel):
    task: str
    conversation_id: str | None = None  # omitted: the bot's current conversation
    conversation: bool = True  # False: the task joins no conversation (routines)
    protected: ProtectedIn | None = None  # a scope check's carried block; omitted: the task itself
    design_comments: list[DesignCommentIn] = Field(default_factory=list, max_length=20)  # on the conversation's newest design revision
    route: Literal["auto", "owner"] = "auto"  # "owner": the Designer takes a revision, whatever the decider would say
    answers_to: str | None = None  # the session id of the reply whose question form this answers
    redo_of: str | None = None  # the session id of a helper's reply the user sends back (Task 10)
    uploads: list[str] = Field(default_factory=list, max_length=10)  # ids of files sent with the message (POST /uploads)
    design_page: str | None = Field(None, max_length=69)  # the page the design pane shows; omitted: the entry page


class RedoTarget(NamedTuple):
    """What a redo sends back: the helper's change (its site version `number`, its `page` and that page's copy)
    and the site version it started from, with that version's copy of the page (`earlier`)."""
    conv: Any
    slug: str
    started: design_sites.SiteVersion
    page: str
    copy: Path
    earlier: Path
    number: int


class FitConfirmIn(BaseModel):
    bot_id: str


# -- app ------------------------------------------------------------------


def create_app(h: Harness) -> FastAPI:
    def _attachment_view(a: dict[str, Any], versions: dict[str, int] | None = None) -> dict[str, Any]:
        """What the GUI sees of an attachment: a name, never the path; a design copy gives its original name and
        the site version it shows (`versions` maps an attachment id to its site version). A copy no site version
        holds shows with no version: its own copy number is never offered as one."""
        site = design_sites.site_ref(a)
        if site is not None:
            return {"id": a["id"], "title": a["title"], "name": site[2], "design": site[0], "version": site[1],
                    "page": site[2], "site": True}
        rev = design_studio.revision_of(h.config.vault_root, Path(a["path"]))
        view: dict[str, Any] = {"id": a["id"], "title": a["title"], "name": rev[2] if rev else Path(a["path"]).name}
        if rev:
            view["design"], view["page"] = rev[0], rev[2]
            if a["id"] in (versions or {}):
                view["version"] = versions[a["id"]]
        return view

    def _designs_view(c: Any) -> tuple[list[dict[str, Any]], dict[str, int]]:
        """The conversation's designs with their site versions (oldest first), and attachment id to site version."""
        root = h.config.vault_root
        out: list[dict[str, Any]] = []
        by_att: dict[str, int] = {}
        for slug in design_sites.designs_of(root, c):
            hist = design_sites.history(root, slug, c)
            title = ""
            for ex in c.exchanges:
                for a in ex.attachments:
                    ref = design_sites.site_ref(a)
                    rev = None if ref else design_studio.revision_of(root, Path(a["path"]))
                    if (ref and ref[0] == slug) or (rev and rev[0] == slug):
                        title = a["title"]
            rows = []
            for v in hist:
                for i in v.att_ids:
                    by_att[i] = v.version
                rows.append({"version": v.version, "att_id": v.att_id, "page": v.page or v.entry,
                             "pages": [v.entry, *sorted(n for n in v.pages if n != v.entry)], "entry": v.entry,
                             "changed": list(v.changed), "added": list(v.added), "removed": list(v.removed),
                             "by": v.by, "line": design_sites.change_line(v)})
            out.append({"design": slug, "title": title, "versions": rows})
        return out, by_att

    def _conversation_view(c: Any) -> dict[str, Any]:
        """A conversation as any route returns it: attachments by name (never the path on disk), and
        no addendum (what the bot read after the user's text)."""
        record = c.to_record()
        designs, by_att = _designs_view(c)
        for ex in record["exchanges"]:
            ex["attachments"] = [_attachment_view(a, by_att) for a in ex.get("attachments", [])]
            ex.pop("addendum", None)
            ex["files"] = [{"id": f.get("id", ""), "name": f.get("name", ""), "kind": f.get("kind", "")}
                           for f in ex.get("files", [])]  # never the path
            ex["bot_name"] = h.bots[ex["bot"]].name if ex.get("bot") in h.bots else ex.get("bot", "")
        record["designs"] = designs
        d, _ = exclusion.redact_obj(record)
        return d

    def _redo_target(bot: Bot, body: TaskIn) -> RedoTarget:
        """What a redo sends back, or a 422. Only the newest exchange, a helper's, that made a site version n whose
        kept source is still there; it started from the highest version below n with an attachment in this
        conversation, which must still hold the helper's page."""
        conv = h.conversations.get(body.conversation_id) if body.conversation_id else h.conversations.current(bot.id)
        if (not body.conversation or conv is None or conv.owner != bot.id or not conv.exchanges
                or conv.exchanges[-1].session_id != body.redo_of):
            raise HTTPException(422, "only the newest change can be redone")
        ex = conv.exchanges[-1]
        helper = h.bots.get(ex.bot) if ex.bot else None
        if helper is None or not helper.places or ex.set_aside:
            raise HTTPException(422, "only a helper's change can be redone")
        root = h.config.vault_root
        mine = next(((a, rev) for a in ex.attachments
                     if (rev := design_studio.revision_of(root, Path(a.get("path") or "")))), None)
        if mine is None:
            raise HTTPException(422, "that change made no new version of the design")
        att, (slug, _, page) = mine
        hist = design_sites.history(root, slug, conv)
        ref = design_sites.site_ref(att)
        number = (ref[1] if ref is not None and ref[0] == slug
                  else next((v.version for v in hist if att["id"] in v.att_ids), None))
        if number is None:
            raise HTTPException(422, "that change made no new version of the design")
        started = max((v for v in hist if v.version < number and v.att_ids), key=lambda v: v.version, default=None)
        if started is None or page not in started.pages or design_studio.before_of(root, Path(att["path"])) is None:
            raise HTTPException(422, studio_helpers.NO_EARLIER)
        earlier = root.resolve() / "designs" / slug / ".versions" / started.pages[page]
        return RedoTarget(conv, slug, started, page, Path(att["path"]), earlier, number)

    def _comment_addendum(bot: Bot, body: TaskIn, comments: list[dict[str, str]],
                          redo: RedoTarget | None = None, conv: Any = None) -> str:
        """The block for a task's design comments, or a 422: they must name the newest site version of the
        conversation the task joins (`conv` when the route resolved it; a redo: the version the helper started
        from), and each a page that version holds (empty: its entry page, which is written into the comment).
        Checked before anything is created, and again after the routing await."""
        if redo is not None:
            slug, v = redo.slug, redo.started
            if any(c["attachment_id"] not in v.att_ids for c in comments):
                raise HTTPException(422, "comments belong on the version the helper started from")
        else:
            if not body.conversation:
                raise HTTPException(422, "design comments need a conversation")
            conv = conv if conv is not None else _task_conv(bot, body)
            if conv is not None and conv.owner != bot.id:
                conv = None
            found = design_sites.newest(h.config.vault_root, conv) if conv is not None else None
            if found is None:
                raise HTTPException(422, "this conversation has no design to comment on")
            slug, v = found
            if any(c["attachment_id"] not in v.att_ids for c in comments):
                raise HTTPException(422, "comments belong on the newest version of the design")
        if any((c.get("page") or v.entry) not in v.pages for c in comments):
            raise HTTPException(422, design_sites.NOT_IN_VERSION.format(n=v.version))
        for c in comments:
            c["page"] = c.get("page") or v.entry
        return design_studio.comment_block(slug, v.version, comments)

    def _check_design_page(bot: Bot, body: TaskIn, conv: Any = None) -> None:
        """422 unless the task's `design_page` is a page of the newest site version of the conversation it joins
        (`conv`, the one the route already resolved, else looked up now). Checked before the route's first await
        and again after each, so the last check comes after the last await."""
        conv = conv if conv is not None else (_task_conv(bot, body) if body.conversation else None)
        found = design_sites.newest(h.config.vault_root, conv) if conv is not None and conv.owner == bot.id else None
        if found is None:
            raise HTTPException(422, "this conversation has no design")
        if body.design_page not in found[1].pages:
            raise HTTPException(422, design_sites.NOT_IN_VERSION.format(n=found[1].version))

    def serve_attachment(path: str, *, opened: bool = False, preview: bool = False, studio: bool = False) -> FileResponse | Response:
        """A file a bot attached, in a room or a one-to-one task. A page that runs script (HTML, SVG) may run
        its inline script and style but reach no network, so it cannot send anything out: not as a thumbnail,
        not in the design pane, and not by navigating its own frame to the bare URL. Only `opened` (a valid
        open token, which the viewer asks for on the user's click) serves it under OPEN_POLICY. `preview`
        closes any other file type too; `studio` adds the pick bridge and is always closed."""
        # re-check at serve time: attach_file vetted the path, but it may have become a symlink or moved since
        try:
            target = Path(path).resolve(strict=True)
        except OSError:
            raise HTTPException(404, "the file is gone") from None
        if not isinstance(h.attachable(str(target)), Path):
            raise HTTPException(404, "the file is gone")
        headers = {"Content-Security-Policy": PREVIEW_CSP, "X-Content-Type-Options": "nosniff"}
        if studio:
            # the design pane's frame: preview policy plus the pick bridge; an oversized or non-HTML file goes as is
            try:
                size = target.stat().st_size
            except OSError:
                raise HTTPException(404, "the file is gone") from None
            if target.suffix.lower() in (".html", ".htm") and size <= design_studio.BRIDGE_MAX_BYTES:
                return Response(design_studio.with_bridge(target.read_bytes()), media_type="text/html",
                                headers={**headers, "Content-Disposition": "inline"})
            preview = True
        page = Path(path).suffix.lower() in CLOSED_SUFFIXES or target.suffix.lower() in CLOSED_SUFFIXES
        closed = preview or (page and not opened)
        # shown inline, not downloaded; the sandbox keeps a bot-made page off this origin
        return FileResponse(target, filename=target.name, content_disposition_type="inline",
                            headers={"Content-Security-Policy": PREVIEW_CSP if closed else OPEN_POLICY,
                                     "X-Content-Type-Options": "nosniff"})

    async def attachment_thumbnail(path: str, width: int) -> Response:
        """An attached picture fitted to `width` (`thumbnails.SIZES`), with serve_attachment's checks; anything that
        is not a raster picture, or one already that small, is served as serve_attachment serves it."""
        if width not in thumbnails.SIZES:
            raise HTTPException(422, f"w must be one of {', '.join(map(str, thumbnails.SIZES))}")
        try:
            target = Path(path).resolve(strict=True)
            st = target.stat()
        except OSError:
            raise HTTPException(404, "the file is gone") from None
        if not isinstance(h.attachable(str(target)), Path):
            raise HTTPException(404, "the file is gone")
        if target.suffix.lower() not in THUMB_SUFFIXES:
            return serve_attachment(path)
        key = (str(target), st.st_mtime_ns, st.st_size, width)
        hit = attachment_thumbs.get(key)
        if hit is None:
            if st.st_size > thumbnails.MAX_SOURCE:
                raise HTTPException(413, "too large to preview")
            try:
                data = await asyncio.to_thread(target.read_bytes)
                small = await asyncio.to_thread(thumbnails.shrink, data, width)
            except OSError:
                raise HTTPException(404, "the file is gone") from None
            except thumbnails.TooLarge:
                raise HTTPException(413, "too large to preview") from None
            hit = (small, "image/webp") if small is not None else (b"", "")  # empty: the original is small enough
            attachment_thumbs.put(key, *hit)
        if not hit[0]:
            return serve_attachment(path)
        return Response(hit[0], media_type=hit[1], headers={"Content-Security-Policy": PREVIEW_CSP,
                        "X-Content-Type-Options": "nosniff", "Content-Disposition": "inline"})

    def mcp_vars() -> dict[str, str | list[str]]:
        """What the harness itself hands mcp.json's ${VAR}s; never a key the user enters."""
        skills = allowed_folders.skill_folders(h.config.skills_dir, h.config.vault_root)
        return {"ZEN_VAULT_ROOT": str(h.config.vault_root), **AllowedFolders.load(h.config.vault_root).server_args(skills)}

    def guard_folders() -> GuardFolders:
        """The folders a guarded server (magick, paddleocr) may reach: the files server's, read fresh on each call."""
        return allowed_folders.reachable(h.config.vault_root)

    def known_bins() -> dict[str, str]:
        """bin -> the full path saved in Settings > Programs, for the MCP servers' `requires` probes."""
        vault = h.config.vault_root
        return {p.bin: s for k, p in tool_paths.PROGRAMS.items() if (s := tool_paths.saved(vault, k))}

    routines = RoutineStore.load(h.config.vault_root)
    for err in routines.errors:  # once per start: the store keeps a bad routine, and a bad file, as it found it
        h.ledger.append(Kind.error, "", "", error=err)

    def start_routine(r: Routine) -> Session:
        bot = h.bots.get(r.bot)
        if bot is None:
            raise RoutineError(f"Routine {r.name!r}: bot {r.bot!r} does not exist.")
        if bot.asked_directly:
            raise RoutineError(f"Routine {r.name!r}: {bot.name} {'reads replies aloud' if bot.narrates else 'works only while ZenBot dreams'} and runs no routine.")
        skill = next((sk for sk in bot.skills if sk.slug == r.skill), None)
        if skill is None:
            raise RoutineError(f"Routine {r.name!r}: skill {r.skill!r} is not attached to {bot.id}.")
        # the events routine's task text is the skill's, so recall is keyed to what the user said they like instead
        recall = h.discover.settings.interests if r.managed_by == EVENTS_MANAGED_BY else ""
        return h.start_task(bot, f"{r.name}: {skill.use}", in_conversation=False, pinned_skills=[r.skill],
                            recall_query=recall)

    scheduler = Scheduler(lambda: routines, start_routine, h.ledger)
    scheduler.verifiers[MUSIC_MANAGED_BY] = h.music.run_failure  # a digest run that saved no digest failed
    scheduler.verifiers[EVENTS_MANAGED_BY] = h.discover.run_failure  # a scout run that saved no digest failed
    h.music.routines, h.music.scheduler = routines, scheduler
    h.discover.routines, h.discover.scheduler = routines, scheduler
    async def sync_unifi_mcp() -> None:
        if h.mcps is None or h.unifi is None:
            return
        cfg = h.unifi.mcp_server_config()
        if cfg is not None:
            await h.mcps.reconnect(cfg)
            st = h.mcps.status()[cfg.name]
            h.ledger.append(Kind.mcp, "", "", event=st["state"], server=cfg.name, transport=st["transport"], tools=st["tools"], error=st["error"])
        else:
            await h.mcps.remove("unifi")

    morning = MorningDigest(h)
    app_routers = [morning_router(morning), music_router(h.music, h), calendar_router(h.calendar), discover_router(h.discover, h),
                   facebook_router(h.discover, h), dream_router(h), speech_router(h), phone_speech_router(h), obsidian_router(h), mail_router(h.mail), telnyx_router(h.telnyx),
                   unifi_router(h.unifi, sync_mcp=sync_unifi_mcp),
                   webcam_router(h.webcam),
                   sonos_router(h.sonos, h.sonos_tools), speakers_router(h.speakers),
                   briefing_router(h.briefing), upload_router(h), skilltuner_router(h),
                   prompttuner_router(h, persist_bot=_persist), phones_router(h),
                   tailscale_router(h.tailscale), retire_router(h)]

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        # warm the memory store first, so it overlaps the MCP connects; the GUI shows an overlay until it ends
        warming = asyncio.create_task(h.warmup.run())
        # MCP servers live as long as the app: connect here, close on shutdown
        saved_mcp_keys = McpKeys.load(h.config.vault_root).servers
        try:
            servers = load_mcp_config(h.config.mcp_config, vars=mcp_vars(), saved=saved_mcp_keys)
        except ValueError as e:
            servers = []
            h.ledger.append(Kind.error, "", "", error=f"mcp config: {e}")
        shipped_names = {c.name for c in servers}
        unifi_cfg = h.unifi.mcp_server_config() if h.unifi is not None else None
        if unifi_cfg is not None and unifi_cfg.name not in shipped_names:
            servers.append(unifi_cfg)
            shipped_names.add(unifi_cfg.name)
        servers += [c for c in UserMcps.load(h.config.vault_root).to_server_configs(saved_mcp_keys) if c.name not in shipped_names]
        vault = h.config.vault_root
        # magick runs from the path in Settings > Programs (install-deps fills it in), else PATH
        runner = MagickRunner(settings_dir(vault) / "magick",
                              binary=lambda: [p] if (p := tool_paths.path_for(vault, "imagemagick")) else None)
        h.mcps = McpRegistry(servers, guards={"magick": MagickGuard(guard_folders, runner), "paddleocr": OcrGuard(guard_folders)}, known_bins=known_bins)
        await h.mcps.connect(h.tools, h.catalog)
        for name, st in h.mcps.status().items():
            h.ledger.append(Kind.mcp, "", "", event=st["state"], server=name, transport=st["transport"], tools=st["tools"], error=st["error"])
            if st["state"] == "needs_install":
                print(f"mcp {name}: needs install \u2014 {st['error']}", flush=True)
        if h.mcps.has("markdownify") and h.markdownify is None:  # ingest's converter for PDF, Office, images, audio
            reg = h.mcps
            h.markdownify = lambda tool, filepath: reg.call("markdownify", tool, {"filepath": filepath})
            h.ingestor = None
            h.__post_init__()
        async def refresh_agents() -> None:
            await h.agents.refresh()
            h.delegator.register(h.tools)  # the tool appears once an agent that is on is found

        refreshing = asyncio.create_task(refresh_agents())  # a hung CLI must not hold startup; GET /agents waits for its own
        h.bootstrap_owner()
        h.learner.restore()  # learn holds waiting in Approvals come back after a restart
        scheduling = asyncio.create_task(scheduler.run())
        h.music.spawn(h.music.start())  # tools, the atlas check and a first scan, when music is on
        await h.discover.start()  # the scout's tools and weekly routine, when discovery is on with a place
        h.calendar.spawn(h.calendar.start())  # a sync now and every 15 minutes, while Google is connected
        await h.sonos.start()  # a look now and every 10 minutes, while Sonos is on
        await h.unifi.start()  # Protect doorbell watcher while UniFi is enabled and configured
        await h.webcam.start()  # presence watcher while webcam is enabled and watching is on
        await h.speakers.start()  # a look for each speaker type that is on, and every 10 minutes after
        stop = asyncio.Event()
        extracting = asyncio.create_task(h.extract_queue.run(stop)) if h.extract_queue else None
        dreaming = asyncio.create_task(h.dreamer.run(stop))  # a pass when the machine is idle and nothing is under way
        # OpenRouter's lists now, then every 6 hours (10 minutes while a model is seen missing, or soon after a hint)
        retiring = asyncio.create_task(h.retirer.run(stop)) if h.retirer is not None else None
        watching = asyncio.create_task(h.skill_watcher.run(stop))  # discovered/ -> catalog; sweeps stale .tmp- folders first
        morning_mail = asyncio.create_task(morning.delivery.run())
        texting = asyncio.create_task(h.telnyx.run())  # reminders and the evening rundown, once a minute
        briefing = asyncio.create_task(h.briefing.run())  # the spoken briefing's slots, every 30 s
        async def sweep_uploads() -> None:
            while True:  # unsent chat uploads older than a day; one named by any conversation is never swept
                try:
                    # each old folder is checked against the live claims and conversations, under the lock
                    n = await asyncio.to_thread(chat_files.sweep, vault, h.upload_in_use, time.time(),
                                                lock=h.uploads_lock)
                    if n:
                        h.ledger.append(Kind.upload, "", "", event="swept", count=n)
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logging.getLogger(__name__).warning("upload sweep failed: %s", type(e).__name__)
                try:
                    if h.output_store is not None:
                        await asyncio.to_thread(h.output_store.sweep, time.time())
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logging.getLogger(__name__).warning("tool output sweep failed: %s", type(e).__name__)
                await asyncio.sleep(3600)

        sweeping = asyncio.create_task(sweep_uploads())

        async def keep_phones() -> None:
            while True:  # phones unused for 90 days are signed out; last-seen times reach the file
                try:
                    h.phone_upkeep()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    logging.getLogger(__name__).warning("phones upkeep failed: %s", type(e).__name__)
                await asyncio.sleep(60)

        if h.phones.read_only:  # the damaged file was kept as phones.json.bad-<time>; no path or contents here
            h.ledger.append(Kind.phones, "", "", event="read_only")
        keeping_phones = asyncio.create_task(keep_phones())
        tailscaling = asyncio.create_task(h.tailscale.run(stop))  # Tailscale's state now and every 60 s
        h.start_summary_measure()  # a local summary model enabled before contexts were measured has none saved
        try:
            yield
        finally:
            sweeping.cancel()
            keeping_phones.cancel()
            tailscaling.cancel()
            # a list read in flight is cut short; a check applies and saves between awaits, so nothing is half-written
            if retiring is not None:
                retiring.cancel()
            await asyncio.gather(sweeping, keeping_phones, tailscaling, *([retiring] if retiring else []),
                                 return_exceptions=True)
            try:
                h.phones.flush(force=True)
            except Exception as e:
                logging.getLogger(__name__).warning("phones flush failed: %s", type(e).__name__)
            morning_mail.cancel()
            texting.cancel()
            briefing.cancel()
            await asyncio.gather(morning_mail, texting, briefing, return_exceptions=True)
            await h.briefing.close()  # a Play now under way is cancelled; announce puts the speakers back
            warming.cancel()
            refreshing.cancel()
            await h.delegator.stop_all()  # every hand-off in flight ends, its tree killed and its end logged
            scheduler.stop()
            await scheduling
            stop.set()
            # a dream's model call in flight is cancelled and its conversation's mark stays; a write in flight finishes
            await h.dreamer.close()
            await dreaming
            await watching  # ends with `stop`
            if extracting is not None:  # the store in flight finishes; the rest of its job runs again at the next start
                await h.extract_queue.shutdown(extracting)
            await h.mcps.close()
            await h.music.close()
            await h.discover.close()  # first: its background refresh reads through the calendar's HTTP client
            await h.calendar.close()
            await h.mail.close()
            await h.unifi.close()  # before Sonos/Telnyx so in-flight doorbell alerts settle cleanly
            await h.webcam.close()  # before Sonos so in-flight spoken greetings settle cleanly
            await h.telnyx.close()
            await h.sonos.close()
            await h.speakers.close()
            await h.stop_summary_measure()
            await h.close_summary_context()
            await h.close_tuner()  # after the dreamer: its pass may still be reading from CaseMark
            if h.speech is not None:
                if h.speech.local is not None:
                    await h.speech.local.close()
                if h.speech.local_model is not None:
                    await h.speech.local_model.close()
            if h.phonon_files is not None:
                await h.phonon_files.close()
            if h.stt_files is not None:
                await h.stt_files.close()
            await h.learner.drain(timeout=30)  # background learn writes land before memory closes; a hung one does not hold shutdown
            # after the worker: the store stops its server and closes; blocks, so off the loop
            await asyncio.to_thread(h.memory.close)

    app = FastAPI(title="zen-agents harness", version="0.0.1", lifespan=lifespan)
    app.state.open_tokens = open_tokens = OpenTokens()
    media_consent = MediaConsent()
    attachment_thumbs = thumbnails.ThumbCache()  # copies of attached pictures, by (path, mtime, size, width)
    for router in app_routers:
        app.include_router(router)
    # added first so CORS (added next) wraps it: a 401 and a preflight still carry the CORS headers
    app.add_middleware(api_auth.AuthMiddleware, auth=lambda: h.auth)
    app.add_middleware(CORSMiddleware, allow_origins=list(h.config.gui_origins), allow_methods=["*"], allow_headers=["*"])
    # a page that rebinds DNS to 127.0.0.1 is same-origin to the browser, so CORS never applies; the Host header still names the attacker
    # the tailnet names come from the service, read on every request; a name seen under Funnel is never served
    app.add_middleware(HostCheck, allowed=lambda: {h.config.host, "127.0.0.1", "localhost", *h.tailscale.allowed_names()})

    ops_r, reconnect_mcp = ops_router(
        h, mcp_vars=mcp_vars, routines=routines, scheduler=scheduler,
        refresh_windows_path=lambda: refresh_windows_path(),
    )
    design_r, site_page = design_router(h, conversation_view=_conversation_view, preview_csp=PREVIEW_CSP)
    app.include_router(settings_router(h, media_consent=media_consent, mcp_vars=mcp_vars, reconnect_mcp=reconnect_mcp))
    app.include_router(ops_r)
    app.include_router(memory_router(h, scan_dir_fn=lambda *a, **kw: scan_dir(*a, **kw)))
    app.include_router(design_r)
    app.include_router(room_router(h, open_tokens=open_tokens, serve_attachment=serve_attachment,
                                   attachment_thumbnail=attachment_thumbnail))

    app.state.harness = h

    @app.get("/health")
    async def health(request: Request) -> dict[str, Any]:
        if not h.auth.bearer_ok(request.headers.get("authorization")):
            return {"ok": True}  # a probe without the token learns only that something answers
        return {
            "ok": True, "provider": h.provider.kind, "scorer": h.scorer.kind if h.scorer else None,
            "selector": h.loop.selector.kind, "supervisor": h.supervisor.kind if h.supervisor else None,
            "compaction": h.compactor is not None, "bots": len(h.bots), "sessions": len(h.sessions),
            "memory": h.memory.kind, "recall": h.recall.kind, "mcps": len(h.mcps.connected()) if h.mcps else 0,
            "warmup": h.warmup.state,
            "shell_sandbox": h.tools.sandbox.status() if h.tools and h.tools.sandbox else None,
        }

    # bots

    @app.get("/bots")
    async def list_bots() -> list[dict[str, Any]]:
        return [{**b.to_dict(), "sees_images": h.sees_images(b)} for b in h.bots.values()]

    @app.get("/bots/{bot_id}/conversations")
    async def list_conversations(bot_id: str) -> dict[str, Any]:
        _bot(h, bot_id)
        cur = h.conversations.current(bot_id)
        d, _ = exclusion.redact_obj({
            "current": cur.id if cur else None,
            "conversations": [c.brief() for c in h.conversations.for_owner(bot_id)],
        })
        return d

    @app.post("/bots/{bot_id}/conversations", status_code=201)
    async def new_conversation(bot_id: str) -> dict[str, Any]:
        _bot(h, bot_id)
        d, _ = exclusion.redact_obj(h.conversations.start_new(bot_id).brief())
        return d

    @app.get("/conversations")
    async def recent_conversations(limit: int = 5) -> dict[str, Any]:
        """The newest one-to-one conversations across every bot, for the Conversations page."""
        recent = h.conversations.recent(set(h.bots), max(1, min(limit, 50)))
        d, _ = exclusion.redact_obj({"conversations": [{**c.brief(), "owner": c.owner} for c in recent]})
        return d

    @app.get("/conversations/{conv_id}")
    async def get_conversation(conv_id: str) -> dict[str, Any]:
        c = h.conversations.get(conv_id)
        if c is None:
            raise HTTPException(404, "no such conversation")
        return _conversation_view(c)

    # Open tokens. A page served closed (PREVIEW_CSP) cannot obtain one: its fetch and XHR are blocked by
    # `default-src 'none'`, and the sandbox (no allow-forms) refuses its form posts. So a closed page cannot
    # open itself; only the GUI's viewer asks, when the user opens an attachment.
    @app.post("/conversations/{conv_id}/attachments/{attachment_id}/open")
    async def open_conversation_attachment(conv_id: str, attachment_id: str) -> dict[str, str]:
        if h.conversations.attachment(conv_id, attachment_id) is None:
            raise HTTPException(404, "no such attachment")
        return {"token": open_tokens.issue(("conversation", conv_id, attachment_id))}

    @app.get("/conversations/{conv_id}/attachments/{attachment_id}")
    async def conversation_attachment(conv_id: str, attachment_id: str, preview: str = "",
                                      studio: str = "", open_: str = Query("", alias="open"), w: int = 0) -> Response:
        att = h.conversations.attachment(conv_id, attachment_id)
        if att is None:
            raise HTTPException(404, "no such attachment")
        if att.get("site"):
            ref = design_sites.site_ref(att)
            conv = h.conversations.get(conv_id)
            if ref is None or conv is None:
                raise HTTPException(404, "no such attachment")
            opened = bool(open_) and open_tokens.redeem(open_, ("conversation", conv_id, attachment_id))
            opened = opened and studio != "1"
            return site_page(ref[0], ref[1], ref[2], studio == "1", conv, OPEN_POLICY if opened else PREVIEW_CSP)
        if w and not studio and not open_:
            return await attachment_thumbnail(att["path"], w)
        # a token is spent by the first GET that shows it, even one it does not open (wrong file, studio)
        opened = bool(open_) and open_tokens.redeem(open_, ("conversation", conv_id, attachment_id))
        return serve_attachment(att["path"], opened=opened and studio != "1", preview=preview == "1",
                                studio=studio == "1")

    @app.post("/bots/{bot_id}/conversations/{conv_id}/current")
    async def select_conversation(bot_id: str, conv_id: str) -> dict[str, Any]:
        _bot(h, bot_id)
        try:
            c = h.conversations.select(bot_id, conv_id)
        except KeyError:
            raise HTTPException(404, "no such conversation") from None
        return _conversation_view(c)

    @app.post("/bots", status_code=201)
    async def create_bot(body: BotIn) -> dict[str, Any]:
        bot = Bot(name=body.name, role=body.role, instructions=body.instructions, id="", mcps=list(body.mcps))
        _attach(h, bot, body.skills)
        choice = Choice(body.model.provider, body.model.model) if body.model else None
        if choice is not None:
            try:
                check_choice(h.provider_store, choice, "text", "The bot's model")
            except ProviderStoreError as ex:
                raise HTTPException(422, str(ex)) from None
        _persist(h, bot)  # assigns the id from the file name
        h.add_bot(bot)
        if choice is not None:
            h.set_bot_model(bot, choice)
        return bot.to_dict()

    @app.get("/bots/{bot_id}")
    async def get_bot(bot_id: str) -> dict[str, Any]:
        return _bot(h, bot_id).to_dict()

    @app.patch("/bots/{bot_id}")
    async def patch_bot(bot_id: str, body: BotPatch) -> dict[str, Any]:
        bot = _bot(h, bot_id)
        if bot.closed and body.mcps is not None and list(body.mcps) != list(bot.mcps):
            raise HTTPException(422, "This bot's tools are fixed in its file.")
        if bot.asked_directly and body.mcps:  # its file would no longer load with any
            who = "The Narrator" if bot.narrates else ("SkillTuner" if bot.tunes_skills else "PromptTuner")
            raise HTTPException(422, f"{who} has no tool groups.")
        if body.name is not None:
            bot.name = body.name
        if body.role is not None:
            bot.role = body.role
        if body.instructions is not None:
            bot.instructions = body.instructions
        if "model" in body.model_fields_set:
            try:
                h.set_bot_model(bot, Choice(body.model.provider, body.model.model) if body.model else None)
            except ProviderStoreError as ex:
                raise HTTPException(422, str(ex)) from None
        if body.skills is not None:
            bot.skills = []
            _attach(h, bot, body.skills)
        if body.mcps is not None:
            bot.mcps = list(body.mcps)
        _persist(h, bot)
        return bot.to_dict()

    # skills

    @app.get("/skills")
    async def list_skills() -> list[dict[str, Any]]:
        return [e.to_dict() for e in h.catalog.entries()]

    # skill fit: suggest, then the user confirms. Never auto attach.

    @app.post("/skills/{slug}/fit", status_code=201)
    async def suggest_fit(slug: str) -> dict[str, Any]:
        if h.fit is None:
            raise HTTPException(503, "no scorer configured; fit is unavailable")
        skill = h.catalog.skill(slug)
        if skill is None:
            raise HTTPException(404, "no such skill")
        if not h.bots:
            raise HTTPException(409, "no bots to fit against")
        return (await h.fit.suggest(skill, list(h.bots.values()))).to_dict()

    @app.get("/fits")
    async def list_fits(state: str | None = None) -> list[dict[str, Any]]:
        return [s.to_dict() for s in h.fit.list(state)] if h.fit else []

    @app.post("/fits/{fit_id}/confirm")
    async def confirm_fit(fit_id: str, body: FitConfirmIn) -> dict[str, Any]:
        if h.fit is None or h.fit.get(fit_id) is None:
            raise HTTPException(404, "no such fit")
        bot = _bot(h, body.bot_id)
        try:
            done = h.fit.confirm(fit_id, bot)
        except ValueError as e:
            raise HTTPException(409, str(e)) from None
        _persist(h, bot)
        return done.to_dict()

    @app.post("/fits/{fit_id}/deny")
    async def deny_fit(fit_id: str) -> dict[str, Any]:
        if h.fit is None or h.fit.get(fit_id) is None:
            raise HTTPException(404, "no such fit")
        try:
            return h.fit.deny(fit_id).to_dict()
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    # tasks and sessions

    def _task_conv(bot: Bot, body: TaskIn) -> Any:
        """The conversation a task joins (the one named, else the bot's current one), or None."""
        return h.conversations.get(body.conversation_id) if body.conversation_id else h.conversations.current(bot.id)

    def _require_idle(bot: Bot, body: TaskIn, conv: Any = None) -> None:
        """409 while a studio conversation has a task that has not ended (one task at a time). `conv` is the
        conversation the route already resolved; without it the task's conversation is looked up now."""
        if bot.studio and body.conversation:
            conv = conv if conv is not None else _task_conv(bot, body)
            if conv is not None and conv.owner == bot.id and any(ex.outcome == "pending" for ex in conv.exchanges):
                raise HTTPException(409, "a task is already running in this conversation")

    async def _helper_turn(bot: Bot, body: TaskIn, conv: Any, comments: list[dict[str, str]],
                           addendum: str) -> Session | None:
        """A helper's turn on the design for this task in `conv` (resolved by the route before any await), or
        None when the owner takes it (the route then goes on as before). Only a studio bot's own conversation
        that has a design is routed; the answers to a question form go to the bot that asked."""
        if not (bot.studio and body.conversation):
            return None
        if conv is None or conv.owner != bot.id:
            if body.answers_to:
                raise HTTPException(422, "answers_to is not a reply in this conversation")
            return None
        asked = None
        if body.answers_to:
            asked = next((ex for ex in conv.exchanges if ex.session_id == body.answers_to), None)
            if asked is None:
                raise HTTPException(422, "answers_to is not a reply in this conversation")
        found = design_sites.newest(h.config.vault_root, conv)
        if found is None:
            return None
        slug, v = found
        helpers = [b for b in h.bots.values() if b.places]
        if not helpers:
            return None
        task = body.task.strip()
        protected = body.protected.model_dump() if body.protected else None
        if asked is not None:
            helper = h.bots.get(asked.bot) if asked.bot else None
            if helper is None or not helper.places:
                return None
            scope = ([{**c, "page": c.get("page") or v.entry} for c in asked.comments]
                     if asked.comments and all(c.get("attachment_id") in v.att_ids for c in asked.comments) else [])
            page = _turn_page(scope, body, v)
            if page is None:
                return None
            block = design_studio.comment_block(slug, v.version, scope) if scope else ""
            return h.start_helper(helper, bot, conv, task, scope, block, protected=protected, answers_to=body.answers_to,
                                  page=page)
        if h.scorer is None or body.route != "auto" or body.redo_of:
            return None
        page = _turn_page(comments, body, v)
        if page is None:
            return None  # comments on two pages: only the Designer works on several pages at once
        chosen = await studio_help.pick(h.scorer, h.ledger, bot, helpers, task, comments)
        # the scorer call is an await: another task may have started (or ended, adding a revision) meanwhile
        _require_idle(bot, body, conv)
        if comments:
            _comment_addendum(bot, body, comments, conv=conv)  # still the newest revision, or the same 422
        if chosen is None:
            return None  # the owner's turn: the route checks the page again before it starts the task
        if body.design_page:
            _check_design_page(bot, body, conv)  # the newest version may no longer hold the page
        return h.start_helper(h.bots[chosen], bot, conv, task, comments, addendum, protected=protected, page=page)

    def _turn_page(comments: list[dict[str, str]], body: TaskIn, v: design_sites.SiteVersion) -> str | None:
        """The one page a helper's turn works on: the comments' page when they all name one, None when they name
        two or more; with no comments, the page the pane shows (`design_page`), else the entry page."""
        pages = {c.get("page") or v.entry for c in comments}
        if len(pages) > 1:
            return None
        return next(iter(pages)) if pages else (body.design_page or v.entry)

    def _looking(bot: Bot, body: TaskIn, conv: Any) -> str:
        """The context line naming the page the design pane shows, for a task that goes to the Designer itself:
        the page and number from the newest site version, checked again here (after the routing await). The page
        passes the page rule, so the line carries no free text."""
        if not body.design_page or conv is None or conv.owner != bot.id:
            return ""
        found = design_sites.newest(h.config.vault_root, conv)
        if found is None or body.design_page not in found[1].pages:
            return ""
        return f"The user is looking at {body.design_page} of Version {found[1].version}."

    @app.post("/bots/{bot_id}/tasks", status_code=202)
    async def start_task(bot_id: str, body: TaskIn) -> dict[str, Any]:
        bot = _bot(h, bot_id)
        if bot.asked_directly:
            raise HTTPException(409, NARRATOR_NO_TASK if bot.narrates else (TUNER_NO_TASK if bot.tunes_skills else PROMPT_TUNER_NO_TASK))
        if not body.task.strip() and not body.uploads:
            raise HTTPException(422, "task is empty")
        if not h.bound:
            raise HTTPException(503, UnboundProvider.MESSAGE)
        # claimed before the first await, so DELETE /uploads/{id} and the sweep leave them; the exchange names
        # them before this returns, and the claim is released only then (or when the send fails). A count: two
        # sends of one id each hold it
        sending = list(dict.fromkeys(body.uploads))
        h.claim_uploads(sending)
        try:
            return await _start_task(bot, body)
        finally:
            h.release_uploads(sending)

    async def _start_task(bot: Bot, body: TaskIn) -> dict[str, Any]:
        if body.design_page:  # before any await: a page the newest version lacks starts nothing
            _check_design_page(bot, body)
        # every file is read once, here, before the last check: no await lies between that check and the task
        files: list[tuple[chat_files.Upload, bytes]] = []
        for upload_id in dict.fromkeys(body.uploads):
            try:
                files.append(await asyncio.to_thread(chat_files.read, h.config.vault_root, upload_id))
            except chat_files.FileRefused as e:
                raise HTTPException(422, str(e)) from None
        if sum(up.kind == "image" for up, _ in files) > MAX_PICTURES:
            raise HTTPException(422, TOO_MANY_PICTURES)
        if body.design_page:  # again after the reads: a version made meanwhile may lack the page
            _check_design_page(bot, body)
        _require_idle(bot, body)
        comments = [c.model_dump() for c in body.design_comments]
        redo = _redo_target(bot, body) if body.redo_of else None
        addendum = _comment_addendum(bot, body, comments, redo) if comments else ""
        conversation_id = body.conversation_id or None
        if redo is None:
            # resolved once: a change of the bot's current conversation during the await cannot move the task
            conv = _task_conv(bot, body) if bot.studio and body.conversation else None
            if conv is not None and conv.owner == bot.id:
                conversation_id = conv.id
            # a message with files always goes to the owner, as route "owner": the helpers' worksheets never see them
            helped = None if files else await _helper_turn(bot, body, conv, comments, addendum)
            if helped is not None:
                return {"session_id": helped.id, "state": str(helped.state)}
            _require_idle(bot, body, conv)  # the routing await may have let another task start
            if body.design_page:
                _check_design_page(bot, body, conv)  # or made a version without the page
            looking = _looking(bot, body, conv)
        else:
            # everything is checked; from here no await until the task starts, so nothing else can start
            # only the helper's page goes back, from the copy the version it started from holds
            conv = redo.conv
            looking = ""
            if why := studio_helpers.restore(h.config.vault_root, redo.copy, redo.earlier):
                raise HTTPException(422, why)
            h.conversations.set_aside(conv.id, body.redo_of)
            h.ledger.append(Kind.design_part, conv.exchanges[-1].bot, body.redo_of, event="redo",
                            set_aside=redo.number, restored=redo.started.version)
        try:
            session = h.start_task(bot, body.task.strip(), conversation_id=conversation_id,
                                   in_conversation=body.conversation,
                                   protected=body.protected.model_dump() if body.protected else None,
                                   comments=comments,
                                   addendum=addendum, answers_to=body.answers_to or "", files=files,
                                   looking=looking)
        except KeyError:
            raise HTTPException(404, "no such conversation") from None
        return {"session_id": session.id, "state": str(session.state)}

    @app.get("/sessions")
    async def list_sessions() -> list[dict[str, Any]]:
        return [_session_brief(s) for s in h.sessions.values()]

    @app.get("/sessions/{session_id}")
    async def get_session(session_id: str) -> dict[str, Any]:
        return _session(h, session_id).to_dict(redact=exclusion.redact_obj)

    @app.post("/sessions/{session_id}/stop")
    async def stop_session(session_id: str) -> dict[str, Any]:
        _session(h, session_id)
        return _session_brief(h.stop(session_id))

    @app.post("/sessions/{session_id}/resume")
    async def resume_session(session_id: str) -> dict[str, Any]:
        s = _session(h, session_id)
        if not h.pause.resume(session_id, reason="user"):
            raise HTTPException(409, f"session is {s.state}, not paused")
        return _session_brief(s)

    @app.post("/sessions/{session_id}/wrap-up")
    async def wrap_up_session(session_id: str, body: NothingIn) -> dict[str, Any]:
        _session(h, session_id)
        try:
            return _session_brief(h.wrap_up(session_id))
        except ValueError as e:
            raise HTTPException(409, str(e)) from None

    @app.post("/sessions/{session_id}/retry")
    async def retry_session(session_id: str) -> dict[str, Any]:
        s = _session(h, session_id)
        if not h.pause.is_paused(session_id):
            raise HTTPException(409, f"session is {s.state}, not paused")
        resumed = await h.pause.retry(session_id)
        return {**_session_brief(s), "resumed": resumed}

    # scope: the decider spots a change of goal or constraints; the user confirms before the block is rewritten

    @app.post("/sessions/{session_id}/scope")
    async def scope_check(session_id: str, body: ScopeIn) -> dict[str, Any]:
        s = _session(h, session_id)
        if h.scorer is None:
            raise HTTPException(503, "no scorer configured; scope checks are unavailable")
        if not body.text.strip():
            raise HTTPException(422, "text is empty")
        change = await h.scope_guard(s).check(body.text.strip(), bot_id=s.bot_id, session_id=s.id)
        d = _scope_dict(change)
        s.scope_pending = d if change.changed else None
        return d

    @app.post("/sessions/{session_id}/scope/confirm")
    async def scope_confirm(session_id: str, body: ScopeConfirmIn) -> dict[str, Any]:
        s = _session(h, session_id)
        guard = h.scope_guards.get(session_id)
        if guard is None or guard.pending is None:
            raise HTTPException(409, "no scope change is pending")
        block = guard.confirm(task=body.task, constraints=body.constraints)
        s.protected = block.to_dict()
        s.scope_pending = None
        return {"protected": s.protected, "confirm": str(ConfirmState.confirmed)}

    @app.post("/sessions/{session_id}/scope/reject")
    async def scope_reject(session_id: str) -> dict[str, Any]:
        s = _session(h, session_id)
        guard = h.scope_guards.get(session_id)
        if guard is None or guard.pending is None:
            raise HTTPException(409, "no scope change is pending")
        guard.reject()
        s.scope_pending = None
        return {"protected": s.protected, "confirm": str(ConfirmState.denied)}

    @app.get("/memory/cache")
    async def cache_facts(session_id: str) -> list[dict[str, Any]]:
        _session(h, session_id)
        return [f.to_dict() for f in h.cache.facts(session_id)]

    @app.post("/memory/cache", status_code=201)
    async def cache_add(session_id: str, body: CacheFactIn) -> dict[str, Any]:
        s = _session(h, session_id)
        if not body.text.strip():
            raise HTTPException(422, "text is empty")
        return h.cache.add(s.id, s.bot_id, body.text.strip(), body.entities).to_dict()

    @app.get("/sessions/{session_id}/events")
    async def session_events(session_id: str) -> StreamingResponse:
        _session(h, session_id)

        async def gen():
            for e in h.ledger.tail(0, session_id=session_id):
                yield _sse(e.to_dict())
            q = h.ledger.subscribe()
            tq = h.subscribe_tokens(session_id)
            try:
                while True:
                    while not tq.empty():
                        yield _sse({"kind": "token", "text": tq.get_nowait()})
                    s = h.sessions[session_id]
                    # `end` tells the GUI to reload the conversation, so it waits for the run's task to finish too:
                    # the exchange (reply and attachments) is saved after the turn note, which is a model call
                    task = h.tasks.get(session_id)
                    over = task is None or task.done()
                    if s.state in (SessionState.done, SessionState.stopped, SessionState.failed) and over and q.empty() and tq.empty():
                        yield _sse({"kind": "end", "state": str(s.state)})
                        return
                    ledger_wait = asyncio.create_task(q.get())
                    token_wait = asyncio.create_task(tq.get())
                    try:
                        done, pending = await asyncio.wait(
                            {ledger_wait, token_wait}, timeout=1.0, return_when=asyncio.FIRST_COMPLETED
                        )
                    except BaseException:
                        ledger_wait.cancel()
                        token_wait.cancel()
                        raise
                    for p in pending:
                        p.cancel()
                    if pending:
                        await asyncio.gather(*pending, return_exceptions=True)
                    if token_wait in done and not token_wait.cancelled():
                        yield _sse({"kind": "token", "text": token_wait.result()})
                    if ledger_wait in done and not ledger_wait.cancelled():
                        # Flush any tokens queued before this ledger event (e.g. pause/turn) so late deltas
                        # never arrive after a pause has cleared partial streamed text in the GUI.
                        while not tq.empty():
                            yield _sse({"kind": "token", "text": tq.get_nowait()})
                        e = ledger_wait.result()
                        if e.session_id == session_id:
                            yield _sse(e.to_dict())
            finally:
                h.ledger.unsubscribe(q)
                h.unsubscribe_tokens(session_id, tq)

        return StreamingResponse(gen(), media_type="text/event-stream")

    return app


def _persist(h: Harness, bot: Bot) -> None:
    """The bot's identity lives in <vault>-bots/<id>.md; a new bot gets its id from the file name. A new bot never takes
    a shipped bot's id (a later sync would read it as that bot), and skill refs the catalog could not load are kept,
    since the app never shows them, so no edit there means to drop them."""
    shipped = h.config.bot_prompts_dir
    taken = set(h.bots) | ({f.stem for f in shipped.glob("*.md")} if shipped.is_dir() else set())
    skills = [s.slug for s in bot.skills]
    if bot.id:
        target = h.config.bots_write_dir / f"{bot.id}.md"
        stood_in = False  # the bot loaded is not this file (the sync's shipped stand-in): keep the file, never write over it
        try:
            old = parse_bot_prompt(target.read_text(encoding="utf-8"), bot.id)
            stood_in = bot_flags(old) != bot_flags(bot)
        except FileNotFoundError:
            old = None
        except (OSError, ValueError, yaml.YAMLError):
            old, stood_in = None, True
        if not bot.asked_directly:  # neither may list skills: a kept ref would make the file not load
            for ref in (old.skills or []) if old is not None and not stood_in else []:
                if ref not in skills and h.catalog.skill(ref) is None:
                    skills.append(ref)
        if stood_in:
            kept = target.with_name(f"{target.name}.replaced-{int(time.time())}")
            os.replace(target, kept)  # not *.md, so never loaded as a bot
            h.ledger.append(Kind.bots, bot.id, "", event="replaced", kept=kept.name)
    p = save_bot_prompt(h.config.bots_write_dir, BotPrompt(id=bot.id, name=bot.name, role=bot.role, instructions=bot.instructions, skills=skills, mcps=list(bot.mcps) or None, studio=bot.studio, places=list(bot.places), closed=bot.closed, narrates=bot.narrates, tunes_skills=bot.tunes_skills, tunes_prompts=bot.tunes_prompts, always_skills=list(bot.always_skills)), taken)
    bot.id = p.id


def _attach(h: Harness, bot: Bot, slugs: list[str]) -> None:
    for slug in slugs:
        skill = h.catalog.skill(slug)
        if skill is None:
            raise HTTPException(422, f"unknown skill {slug!r}")
        bot.attach_skill(skill, h.config.max_skills_per_bot)


def _bot(h: Harness, bot_id: str) -> Bot:
    try:
        return h.bots[bot_id]
    except KeyError:
        raise HTTPException(404, "no such bot") from None


def _session(h: Harness, session_id: str) -> Session:
    try:
        return h.sessions[session_id]
    except KeyError:
        raise HTTPException(404, "no such session") from None


def _session_brief(s: Session) -> dict[str, Any]:
    d = s.to_dict(redact=exclusion.redact_obj)
    d.pop("messages", None)
    return d


def _scope_dict(change) -> dict[str, Any]:
    return {
        "changed": change.changed, "probability": change.probability, "new_goal": change.new_goal,
        "new_constraints": change.new_constraints, "confirm": str(change.confirm),
    }


def _sse(obj: dict[str, Any]) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
