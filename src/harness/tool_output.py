"""Tool-output compaction, smart truncation, redacted spill-to-disk, and recall.

Stdlib-only helper used by `ToolRunner` (and wired into `Harness` with a
`ToolOutputStore` rooted at `<vault>-ledger/tool-output/`, which is a private
folder bots cannot read or write directly).

Compactable tools (e.g. `shell`, `hound`, `exa`, `browser`, remote MCPs) get
lossless noise cleanup (ANSI codes, progress-bar `\\r` overwrites, extra blank
lines, repeated identical lines), format-aware compaction for diffs/HTML/base64/
large JSON, and error-preserving head+errors+tail truncation when over `cap`.
Verbatim tools (`files`, `music`, `discover`, `sonos`, `image`, `delegate`,
`attach_file`, `design_*`, `read_tool_output`, etc.) are left byte-for-byte
untouched when within `cap`, and get plain head+tail truncation when over.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.memory.exclusion import ExclusionFilter, exclusion as default_exclusion
from src.memory.ledger import ledger_path_for

if TYPE_CHECKING:
    from .tools import ToolRunner

DEFAULT_OUTPUT_CAP = 20_000
SHELL_LOSSY_THRESHOLD = 4_000
SPILL_SUBDIR = "tool-output"
MAX_SPILL_BYTES = 10_000_000
MAX_SPILL_FILES = 200
MAX_TOTAL_SPILL_BYTES = 100_000_000
DEFAULT_SPILL_TTL_S = 86_400.0
TMP_STALE_S = 300.0
TOKRIM_TIMEOUT_S = 5.0

RECALL_TOOL = "read_tool_output"
RECALL_DEFAULT_CHARS = 12_000
RECALL_MAX_CHARS = 20_000
RECALL_MIN_CHARS = 500

SPILL_ID_RE = re.compile(r"^[0-9a-f]{16}$")

VERBATIM_GROUPS = frozenset({"files", "music", "discover", "sonos", "image"})
VERBATIM_TOOLS = frozenset({
    "delegate",
    "attach_file",
    "invite_to_room",
    "learn_page",
    "design_add_image",
    "design_set_text",
    "design_set_image",
    RECALL_TOOL,
})

ERROR_LINE_RE = re.compile(
    r"(?i)(?:\b(?:error|exception|traceback|failed|fatal|panic|assertionerror|syntaxerror|"
    r"typeerror|valueerror|keyerror|attributeerror|importerror|runtimeerror|oserror|errno|"
    r"segfault|killed|exit\s+code|returncode)\b|^E\s{3,}|^FAILED\s|^\[exit\s+\d+\])"
)

LOCKFILE_NAMES = frozenset({
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "uv.lock",
    "Cargo.lock",
    "poetry.lock",
    "composer.lock",
    "Gemfile.lock",
})

_ANSI_OSC_RE = re.compile(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")
_ANSI_CSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_ANSI_ESC_RE = re.compile(r"\x1b[@-Z\\-_]")

_HTML_TAG_RE = re.compile(r"(?i)<(?:script|style|div|head|body|nav|footer)\b")
_HTML_STRIP_RE = re.compile(
    r"(?is)<script\b[^>]*>.*?</script>|<style\b[^>]*>.*?</style>|<svg\b[^>]*>.*?</svg>|<!--.*?-->"
)
_BASE64_DATA_URI_RE = re.compile(r"data:[^;\s\"']+?;base64,[A-Za-z0-9+/=]{500,}")
_DIFF_HEADER_RE = re.compile(r"(?m)^diff --git ")
_DIFF_PATHS_RE = re.compile(r"^diff --git\s+a/(\S+)\s+b/(\S+)")
_JSON_PATH_TOKEN_RE = re.compile(
    r"""(?:\.?([A-Za-z0-9_-]+)|\[(\d+)\]|\[(?:"([^"]+)"|'([^']+)')\])"""
)
_TKR_RAW_FOOTER_RE = re.compile(r"(?m)^\[tkr:[^\n]*\|\s*raw:\s*[^\n]*\]\s*\Z")
_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_BIN = getattr(os, "O_BINARY", 0)
_NONBLOCK = getattr(os, "O_NONBLOCK", 0)

RECALL_DESCRIPTION = (
    "Read, search, filter errors, or extract a JSON path from a saved full tool output "
    "referenced by a 16-character hex id in a compacted tool result. Saved outputs are "
    "redacted and expire after 24 hours."
)

RECALL_SPEC: dict[str, Any] = {
    "type": "object",
    "properties": {
        "id": {
            "type": "string",
            "description": "The 16-character hex output id shown in the compacted tool result.",
        },
        "start_line": {
            "type": "integer",
            "description": "1-indexed first line to read (default 1).",
        },
        "end_line": {
            "type": "integer",
            "description": "1-indexed inclusive last line to read.",
        },
        "tail": {
            "type": "integer",
            "description": "Read the last N lines of the saved output.",
        },
        "query": {
            "type": "string",
            "description": "Search query (case-insensitive regex, falling back to literal substring).",
        },
        "errors": {
            "type": "boolean",
            "description": "If true, return lines matching common error/traceback patterns with context.",
        },
        "context": {
            "type": "integer",
            "description": "Lines of surrounding context for `query` or `errors` (0-10, default 2).",
        },
        "json_path": {
            "type": "string",
            "description": "Extract a value from JSON output (e.g. `items[0].name`, `data.results`, `[2]`).",
        },
        "max_chars": {
            "type": "integer",
            "description": "Maximum characters to return (500-20000, default 12000).",
        },
    },
    "required": ["id"],
}


def spill_dir(vault_root: Path) -> Path:
    """Private directory beside the vault holding redacted 24h spilled tool outputs."""
    return ledger_path_for(vault_root) / SPILL_SUBDIR


def resolve_tokrim(vault_root: Path) -> str | None:
    """Return the configured/discovered Tokrim (`tkr`) path, or None. Kept module-level so offline tests inert it."""
    from . import tool_paths

    return tool_paths.path_for(vault_root, "tokrim")


def _tokrim_env(tmp_dir: str, max_bytes: int) -> dict[str, str]:
    """Minimal, secret-free environment isolating Tokrim's state and spill dirs inside `tmp_dir`."""
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", ""),
        "TEMP": tmp_dir,
        "TMP": tmp_dir,
        "HOME": tmp_dir,
        "USERPROFILE": tmp_dir,
        "LOCALAPPDATA": tmp_dir,
        "APPDATA": tmp_dir,
        "XDG_DATA_HOME": tmp_dir,
        "XDG_STATE_HOME": tmp_dir,
        "XDG_CONFIG_HOME": tmp_dir,
        "XDG_RUNTIME_DIR": tmp_dir,
        "TOKRIM_SPILL_DIR": tmp_dir,
        "TOKRIM_MAX_BYTES": str(max(1024, int(max_bytes))),
    }
    if sys.platform == "win32":
        for var in ("SYSTEMROOT", "WINDIR", "COMSPEC"):
            if val := os.environ.get(var):
                env[var] = val
        env["NoDefaultCurrentDirectoryInExePath"] = "1"
    return env


def run_tokrim_pipe(
    text: str,
    *,
    tkr_path: str,
    max_bytes: int,
    mode: str | None = None,
    timeout: float = TOKRIM_TIMEOUT_S,
) -> str | None:
    """Run `[tkr_path, "pipe", ...]` in an isolated temp dir with no secrets. Returns None on any failure."""
    argv = [tkr_path, "pipe"]
    if mode:
        argv.append(mode)
    try:
        with tempfile.TemporaryDirectory(prefix="zen-tkr-") as tmp_dir:
            res = subprocess.run(
                argv,
                input=text,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=timeout,
                env=_tokrim_env(tmp_dir, max_bytes),
                cwd=tmp_dir,
                shell=False,
            )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    out = res.stdout.replace("\r\n", "\n")
    if text.strip() and not out.strip():
        return None
    out = _TKR_RAW_FOOTER_RE.sub("", out)
    return out


def _try_tokrim(cleaned: str, *, tool_name: str, tkr_path: str | None, max_bytes: int) -> tuple[str, bool]:
    if not tkr_path:
        return cleaned, False
    out = run_tokrim_pipe(cleaned, tkr_path=tkr_path, max_bytes=max_bytes)
    if tool_name == "shell" and len(cleaned) > max_bytes and (out is None or len(out) > int(len(cleaned) * 0.95)):
        log_out = run_tokrim_pipe(cleaned, tkr_path=tkr_path, max_bytes=max_bytes, mode="--log")
        if log_out is not None and (out is None or len(log_out) < len(out)):
            out = log_out
    if out is not None and len(out) < len(cleaned):
        return out, True
    return cleaned, False


def is_compactable(tool_name: str, group: str | None) -> bool:
    """True for noisy tools (`shell`, web/search/browser/remote MCPs); False for exact/budgeted tools."""
    return tool_name not in VERBATIM_TOOLS and group not in VERBATIM_GROUPS


def clean_noise(text: str) -> str:
    """Lossless cleanup: normalize newlines, strip ANSI escapes, collapse progress `\\r` overwrites,
    trim trailing horizontal whitespace, collapse extra blank lines, and fold 4+ identical lines."""
    if not text:
        return text
    s = text.replace("\r\n", "\n")
    s = _ANSI_OSC_RE.sub("", s)
    s = _ANSI_CSI_RE.sub("", s)
    s = _ANSI_ESC_RE.sub("", s)

    cleaned_lines: list[str] = []
    empty_run = 0
    for line in s.split("\n"):
        if "\r" in line:
            parts = [p for p in line.split("\r") if p]
            line = parts[-1] if parts else ""
        line = line.rstrip(" \t")
        if not line:
            empty_run += 1
            if empty_run == 1:
                cleaned_lines.append("")
        else:
            empty_run = 0
            cleaned_lines.append(line)

    out: list[str] = []
    i = 0
    n = len(cleaned_lines)
    while i < n:
        line = cleaned_lines[i]
        if not line:
            out.append("")
            i += 1
            continue
        j = i + 1
        while j < n and cleaned_lines[j] == line:
            j += 1
        run_len = j - i
        if run_len >= 4:
            out.append(line)
            out.append(f"[... repeated {run_len - 1} more times]")
        else:
            out.extend(cleaned_lines[i:j])
        i = j
    return "\n".join(out)


def _collapse_blank_lines(text: str) -> str:
    lines = text.split("\n")
    out: list[str] = []
    empty_run = 0
    for line in lines:
        if not line.strip():
            empty_run += 1
            if empty_run == 1:
                out.append("")
        else:
            empty_run = 0
            out.append(line)
    return "\n".join(out)


def _compact_diffs(text: str) -> tuple[str, bool]:
    matches = list(_DIFF_HEADER_RE.finditer(text))
    if not matches:
        return text, False
    parts: list[str] = []
    if matches[0].start() > 0:
        parts.append(text[: matches[0].start()])
    lossy = False
    for idx, m in enumerate(matches):
        start = m.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        section = text[start:end]
        nl = section.find("\n")
        header = section if nl == -1 else section[:nl]
        body = "" if nl == -1 else section[nl + 1 :]
        pm = _DIFF_PATHS_RE.match(header)
        if pm:
            path_a, path_b = pm.group(1), pm.group(2)
            base_a = path_a.rsplit("/", 1)[-1]
            base_b = path_b.rsplit("/", 1)[-1]
            if base_b in LOCKFILE_NAMES or base_a in LOCKFILE_NAMES:
                chosen = path_b if base_b in LOCKFILE_NAMES else path_a
                body_lines = len(body.splitlines()) if body else 0
                suffix = "\n" if section.endswith("\n") else ""
                parts.append(f"{header}\n[diff omitted for lockfile: {chosen} ({body_lines} lines)]{suffix}")
                lossy = True
                continue
        parts.append(section)
    return "".join(parts), lossy


def _compact_html(text: str) -> tuple[str, bool]:
    head = text[:2_000].lower()
    is_html = "<!doctype html" in head or "<html" in head or len(_HTML_TAG_RE.findall(text[:20_000])) >= 5
    if not is_html:
        return text, False
    stripped = _HTML_STRIP_RE.sub("", text)
    stripped = _collapse_blank_lines(stripped)
    if len(text) - len(stripped) >= 200:
        return stripped, True
    return text, False


def _compact_json_value(obj: Any, state: list[bool], depth: int = 0) -> Any:
    if isinstance(obj, str):
        if len(obj) > 1_000:
            state[0] = True
            return f"{obj[:600]}... [truncated {len(obj) - 600} chars]"
        return obj
    if isinstance(obj, list):
        if depth >= 12 and obj:
            state[0] = True
            return f"[... nested list ({len(obj)} items) omitted ...]"
        if len(obj) > 8:
            state[0] = True
            head = [_compact_json_value(x, state, depth + 1) for x in obj[:5]]
            tail = [_compact_json_value(x, state, depth + 1) for x in obj[-2:]]
            return [*head, f"<... {len(obj) - 7} more items omitted ...>", *tail]
        return [_compact_json_value(x, state, depth + 1) for x in obj]
    if isinstance(obj, dict):
        if depth >= 12 and obj:
            state[0] = True
            return {"__omitted_keys__": len(obj)}
        items = list(obj.items())
        out: dict[str, Any] = {}
        limit = 40 if len(items) > 50 else len(items)
        for k, v in items[:limit]:
            out[k] = _compact_json_value(v, state, depth + 1)
        if len(items) > 50:
            state[0] = True
            out["__omitted_keys__"] = len(items) - 40
        return out
    return obj


def _compact_json(text: str, cap: int) -> tuple[str, bool]:
    if len(text) <= cap or len(text) > 2_000_000:
        return text, False
    stripped = text.lstrip()
    if not stripped or stripped[0] not in ("{", "["):
        return text, False
    try:
        parsed = json.loads(text)
    except (ValueError, RecursionError):
        return text, False
    state = [False]
    compacted = _compact_json_value(parsed, state, 0)
    rendered = json.dumps(compacted, indent=2, ensure_ascii=False)
    if len(rendered) > cap:
        tight = json.dumps(compacted, separators=(",", ":"), ensure_ascii=False)
        if len(tight) < len(rendered):
            rendered = tight
    if len(rendered) < len(text):
        return rendered, state[0]
    return text, False


def compact_format(text: str, *, tool_name: str, cap: int, allow_lossy: bool) -> tuple[str, bool]:
    """Format-aware lossy compaction for diffs, raw HTML, base64 data URIs, and large JSON."""
    if not allow_lossy or not text:
        return text, False
    del tool_name  # reserved for future per-tool rules
    cur = text
    was_lossy = False

    if "diff --git " in cur:
        cur, changed = _compact_diffs(cur)
        was_lossy = was_lossy or changed

    cur, changed = _compact_html(cur)
    was_lossy = was_lossy or changed

    if len(cur) > cap and "base64," in cur:
        replaced, count = _BASE64_DATA_URI_RE.subn(
            lambda m: f"[base64 data omitted: {len(m.group(0))} chars]",
            cur,
        )
        if count and len(replaced) < len(cur):
            cur = replaced
            was_lossy = True

    if len(cur) > cap:
        cur, changed = _compact_json(cur, cap)
        was_lossy = was_lossy or changed

    return cur, was_lossy


def _cut_head(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    lo = int(limit * 0.85)
    pos = text.rfind("\n", lo, limit)
    if pos != -1:
        return text[:pos]
    return text[:limit]


def _cut_tail(text: str, limit: int) -> str:
    if limit <= 0:
        return ""
    if len(text) <= limit:
        return text
    start = len(text) - limit
    hi = start + max(1, int(limit * 0.15))
    pos = text.find("\n", start, hi)
    if pos != -1 and pos + 1 < len(text):
        return text[pos + 1 :]
    return text[start:]


def _collect_ranges(lines: list[str], match_indices: list[int], context: int, line_offset: int = 0) -> str:
    if not match_indices:
        return ""
    total = len(lines)
    ranges: list[tuple[int, int]] = []
    for idx in match_indices:
        s = max(0, idx - context)
        e = min(total - 1, idx + context)
        if ranges and s <= ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], e))
        else:
            ranges.append((s, e))
    blocks: list[str] = []
    for s, e in ranges:
        blocks.append("\n".join(f"L{line_offset + k + 1}: {lines[k]}" for k in range(s, e + 1)))
    return "\n--\n".join(blocks)


def smart_truncate(text: str, *, cap: int, keep_errors: bool) -> str:
    """Truncate `text` to at most `cap` chars, preserving head, tail, and (optionally) middle error lines."""
    if len(text) <= cap:
        return text
    if cap < 120:
        return text[: max(0, cap)]

    total_len = len(text)
    if keep_errors:
        head_budget = int(cap * 0.52)
        tail_budget = int(cap * 0.30)
        head = _cut_head(text, head_budget)
        tail = _cut_tail(text, tail_budget)
        head_end = len(head)
        tail_start = total_len - len(tail)
        if tail_start > head_end:
            middle = text[head_end:tail_start]
            mid_lines = middle.split("\n")
            line_offset = text[:head_end].count("\n")
            hits = [i for i, line in enumerate(mid_lines) if ERROR_LINE_RE.search(line)]
            if hits:
                mid_budget = min(2_500, int(cap * 0.18))
                highlights = _collect_ranges(mid_lines, hits, context=1, line_offset=line_offset)
                omitted_chars = tail_start - head_end
                omitted_lines = len(mid_lines)
                prefix = (
                    f"\n\n[... {omitted_chars:,} chars / {omitted_lines:,} lines omitted; "
                    f"error highlights from middle ...]\n"
                )
                suffix = "\n[... end highlights ...]\n\n"
                avail_hl = min(mid_budget, cap - len(prefix) - len(suffix) - 40)
                if avail_hl >= 40:
                    if len(highlights) > avail_hl:
                        highlights = _cut_head(highlights, avail_hl - 16) + "\n[... more errors]"
                    mid_block = f"{prefix}{highlights}{suffix}"
                    remaining = cap - len(mid_block)
                    if remaining >= 20:
                        if len(head) + len(tail) > remaining:
                            head_target = int(remaining * (0.52 / 0.82))
                            tail_target = remaining - head_target
                            head = _cut_head(text, head_target)
                            tail = _cut_tail(text, tail_target)
                        result = f"{head}{mid_block}{tail}"
                        if len(result) <= cap:
                            return result

    head_ratio = 0.60 if keep_errors else 0.65
    # Estimate separator size conservatively first, then fit head+tail cleanly around exact counts.
    probe_sep = f"\n\n[... {total_len:,} chars / {total_len:,} lines omitted ...]\n\n"
    remaining = max(0, cap - len(probe_sep))
    head = _cut_head(text, int(remaining * head_ratio))
    tail = _cut_tail(text, remaining - len(head))
    tail_start = total_len - len(tail)
    omitted = text[len(head) : tail_start]
    omitted_chars = len(omitted)
    omitted_lines = omitted.count("\n") + (1 if omitted else 0)
    sep = f"\n\n[... {omitted_chars:,} chars / {omitted_lines:,} lines omitted ...]\n\n"
    result = f"{head}{sep}{tail}"
    if len(result) > cap:
        # Shrink head/tail to exact remaining budget with the real separator.
        rem2 = max(0, cap - len(sep))
        head = _cut_head(text, int(rem2 * head_ratio))
        tail = _cut_tail(text, rem2 - len(head))
        result = f"{head}{sep}{tail}"
    return result[:cap] if len(result) > cap else result


@dataclass(frozen=True)
class SpillRecord:
    id: str
    tool: str
    path: Path
    total_chars: int
    total_lines: int
    truncated_spill: bool


def _parse_json_path(path: str) -> list[str | int] | None:
    s = path.strip()
    if not s:
        return None
    if s.startswith("$"):
        s = s[1:]
        if not s:
            return []
        if s.startswith("."):
            s = s[1:]
    tokens: list[str | int] = []
    pos = 0
    while pos < len(s):
        m = _JSON_PATH_TOKEN_RE.match(s, pos)
        if not m:
            return None
        key, idx, dq, sq = m.groups()
        if idx is not None:
            tokens.append(int(idx))
        elif dq is not None:
            tokens.append(dq)
        elif sq is not None:
            tokens.append(sq)
        else:
            tokens.append(key)
        pos = m.end()
    return tokens


def _extract_json_path(data: Any, path: str) -> tuple[bool, Any]:
    tokens = _parse_json_path(path)
    if tokens is None:
        return False, f"Invalid json_path {path!r}."
    cur = data
    for tok in tokens:
        if isinstance(tok, int):
            if isinstance(cur, list) and -len(cur) <= tok < len(cur):
                cur = cur[tok]
            elif isinstance(cur, dict) and str(tok) in cur:
                cur = cur[str(tok)]
            else:
                return False, f"Index [{tok}] not found in json_path {path!r}."
        else:
            if isinstance(cur, dict) and tok in cur:
                cur = cur[tok]
            else:
                return False, f"Key {tok!r} not found in json_path {path!r}."
    return True, cur


def _truncate_recall(header: str, body: str, max_chars: int, *, keep_tail: bool = False) -> str:
    full = f"{header}\n{body}" if body else header
    if len(full) <= max_chars:
        return full
    note = "\n[... recall output truncated; narrow line range or increase max_chars ...]"
    budget = max_chars - len(header) - 1 - len(note)
    if budget <= 0:
        return full[:max_chars]
    if keep_tail:
        head_note = "[... earlier lines omitted; narrow tail or raise max_chars ...]\n"
        t_budget = max_chars - len(header) - 1 - len(head_note)
        if t_budget <= 0:
            return full[:max_chars]
        return f"{header}\n{head_note}{_cut_tail(body, t_budget)}"
    return f"{header}\n{_cut_head(body, budget)}{note}"


def _write_atomic(target: Path, data: bytes) -> None:
    tmp = target.with_suffix(".tmp")
    flags = os.O_CREAT | os.O_WRONLY | os.O_TRUNC | _NOFOLLOW | _BIN
    try:
        fd = os.open(tmp, flags, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        tmp.replace(target)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _read_regular_text(path: Path, max_bytes: int) -> str | None:
    """Open `path` without following symlinks, confirm regular single-link file, and decode UTF-8."""
    try:
        st_name = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(st_name.st_mode):
        raise ValueError("refused")
    flags = os.O_RDONLY | _NOFOLLOW | _BIN | _NONBLOCK
    fd = os.open(path, flags)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1:
            raise ValueError("refused")
        raw = f.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raw = raw[:max_bytes]
    return raw.decode("utf-8", errors="replace")


class ToolOutputStore:
    """Stores redacted full tool outputs in `<vault>-ledger/tool-output/` and serves targeted reads."""

    def __init__(
        self,
        root: Path,
        *,
        redactor: ExclusionFilter | None = None,
        max_spill_bytes: int = MAX_SPILL_BYTES,
        max_files: int = MAX_SPILL_FILES,
        max_total_bytes: int = MAX_TOTAL_SPILL_BYTES,
        ttl_s: float = DEFAULT_SPILL_TTL_S,
    ) -> None:
        self.root = Path(root)
        self.redactor = redactor or default_exclusion
        self.max_spill_bytes = max_spill_bytes
        self.max_files = max_files
        self.max_total_bytes = max_total_bytes
        self.ttl_s = ttl_s

    def save(self, raw: str, *, tool: str, bot_id: str = "", session_id: str = "") -> SpillRecord:
        del bot_id, session_id  # reserved for future attribution/cleanup
        clean, _ = self.redactor.redact(raw)
        total_chars = len(clean)
        total_lines = clean.count("\n") + (1 if clean else 0)
        encoded = clean.encode("utf-8")
        truncated_spill = False
        if len(encoded) > self.max_spill_bytes:
            marker = f"\n[spill truncated at {self.max_spill_bytes} bytes]\n".encode("utf-8")
            keep = max(0, self.max_spill_bytes - len(marker))
            prefix = encoded[:keep].decode("utf-8", errors="ignore").encode("utf-8")
            encoded = prefix + marker
            truncated_spill = True

        self.root.mkdir(parents=True, exist_ok=True)
        spill_id = secrets.token_hex(8)
        target = self.root / f"{spill_id}.txt"
        _write_atomic(target, encoded)
        return SpillRecord(
            id=spill_id,
            tool=tool,
            path=target,
            total_chars=total_chars,
            total_lines=total_lines,
            truncated_spill=truncated_spill,
        )

    def sweep(self, now: float | None = None) -> int:
        if not self.root.is_dir():
            return 0
        ts = time.time() if now is None else now
        removed = 0
        kept: list[tuple[float, int, Path]] = []
        try:
            entries = list(os.scandir(self.root))
        except OSError:
            return 0
        for entry in entries:
            p = Path(entry.path)
            try:
                st = p.lstat()
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            name = entry.name
            age = ts - st.st_mtime
            if name.endswith(".tmp"):
                if age >= TMP_STALE_S:
                    try:
                        p.unlink(missing_ok=True)
                        removed += 1
                    except OSError:
                        pass
                continue
            if name.endswith(".txt") and SPILL_ID_RE.fullmatch(name[:-4]):
                if age >= self.ttl_s:
                    try:
                        p.unlink(missing_ok=True)
                        removed += 1
                    except OSError:
                        pass
                else:
                    kept.append((st.st_mtime, st.st_size, p))

        kept.sort(key=lambda item: item[0])
        total_bytes = sum(item[1] for item in kept)
        count = len(kept)
        for _mtime, size, p in kept:
            if count <= self.max_files and total_bytes <= self.max_total_bytes:
                break
            try:
                p.unlink(missing_ok=True)
                removed += 1
                count -= 1
                total_bytes -= size
            except OSError:
                pass
        return removed

    def read(
        self,
        id: str,
        *,
        start_line: int | None = None,
        end_line: int | None = None,
        tail: int | None = None,
        query: str | None = None,
        errors: bool = False,
        context: int = 2,
        json_path: str | None = None,
        max_chars: int = RECALL_DEFAULT_CHARS,
    ) -> str:
        if not isinstance(id, str) or not SPILL_ID_RE.fullmatch(id):
            return "Invalid output id: expected a 16-character hex id."
        target = self.root / f"{id}.txt"
        try:
            text = _read_regular_text(target, self.max_spill_bytes + 4_096)
        except (ValueError, OSError):
            return f"No saved output found for id '{id}'. Saved outputs expire after 24 hours."
        if text is None:
            return f"No saved output found for id '{id}'. Saved outputs expire after 24 hours."

        limit = max(RECALL_MIN_CHARS, min(RECALL_MAX_CHARS, int(max_chars)))
        ctx = max(0, min(10, int(context)))

        if json_path is not None:
            try:
                parsed = json.loads(text)
            except ValueError as e:
                return f"Saved output '{id}' is not valid JSON ({e})."
            ok, val = _extract_json_path(parsed, json_path)
            if not ok:
                return f"[output {id}: {val}]"
            rendered = json.dumps(val, indent=2, ensure_ascii=False)
            header = f"[output {id}: json_path {json_path!r}]"
            return _truncate_recall(header, rendered, limit)

        lines = text.split("\n")
        total_lines = len(lines)

        if errors:
            hits = [i for i, line in enumerate(lines) if ERROR_LINE_RE.search(line)]
            if not hits:
                return f"[output {id}: 0 error lines across {total_lines} lines]"
            body = _collect_ranges(lines, hits, context=ctx)
            header = f"[output {id}: {len(hits)} error line(s) across {total_lines} lines]"
            return _truncate_recall(header, body, limit)

        if query is not None and query != "":
            if len(query) > 200:
                pat = re.compile(re.escape(query), re.IGNORECASE)
            else:
                try:
                    pat = re.compile(query, re.IGNORECASE)
                except re.error:
                    pat = re.compile(re.escape(query), re.IGNORECASE)
            hits = [i for i, line in enumerate(lines) if pat.search(line)]
            if not hits:
                return f"[output {id}: 0 matches for {query!r} across {total_lines} lines]"
            body = _collect_ranges(lines, hits, context=ctx)
            header = f"[output {id}: {len(hits)} match(es) for {query!r} across {total_lines} lines]"
            return _truncate_recall(header, body, limit)

        if tail is not None:
            n_tail = max(1, int(tail))
            start_idx = max(0, total_lines - n_tail)
            body = "\n".join(f"L{i + 1}: {lines[i]}" for i in range(start_idx, total_lines))
            header = f"[output {id}: last {total_lines - start_idx} line(s) of {total_lines}]"
            return _truncate_recall(header, body, limit, keep_tail=True)

        first = max(1, int(start_line) if start_line is not None else 1)
        if first > total_lines:
            return f"[output {id}: start_line {first} is past end ({total_lines} lines)]"
        last_req = total_lines if end_line is None else min(total_lines, max(first, int(end_line)))

        chosen: list[str] = []
        used = 0
        # Reserve room for the header and potential continuation hint.
        header_reserve = 140
        budget = max(80, limit - header_reserve)
        last_shown = first - 1
        for line_no in range(first, last_req + 1):
            row = f"L{line_no}: {lines[line_no - 1]}"
            cost = len(row) + (1 if chosen else 0)
            if chosen and used + cost > budget:
                break
            if not chosen and len(row) > budget:
                chosen.append(row[:budget])
                used += budget
                last_shown = line_no
                break
            chosen.append(row)
            used += cost
            last_shown = line_no

        body = "\n".join(chosen)
        header = f"[output {id}: lines {first}-{last_shown} of {total_lines}]"
        if last_shown < total_lines:
            hint = f"\n[... more lines remain; call {RECALL_TOOL}(id=\"{id}\", start_line={last_shown + 1}) ...]"
            if len(header) + 1 + len(body) + len(hint) <= limit:
                return f"{header}\n{body}{hint}"
        return f"{header}\n{body}"

    def register(self, tools: "ToolRunner") -> None:
        """Register `read_tool_output` as a built-in tool (idempotent; hidden from closed bots)."""

        async def _recall(
            id: str,
            start_line: int | None = None,
            end_line: int | None = None,
            tail: int | None = None,
            query: str | None = None,
            errors: bool = False,
            context: int = 2,
            json_path: str | None = None,
            max_chars: int = RECALL_DEFAULT_CHARS,
        ) -> str:
            return await asyncio.to_thread(
                self.read,
                id,
                start_line=start_line,
                end_line=end_line,
                tail=tail,
                query=query,
                errors=errors,
                context=context,
                json_path=json_path,
                max_chars=max_chars,
            )

        tools.register(RECALL_TOOL, RECALL_DESCRIPTION, RECALL_SPEC, _recall)


def _safe_save(store: ToolOutputStore | None, raw: str, *, tool_name: str, caller: tuple[str, str]) -> SpillRecord | None:
    if store is None:
        return None
    try:
        return store.save(raw, tool=tool_name, bot_id=caller[0], session_id=caller[1])
    except OSError:
        return None


def process_tool_output(
    text: str,
    *,
    tool_name: str,
    group: str | None,
    cap: int = DEFAULT_OUTPUT_CAP,
    store: ToolOutputStore | None = None,
    caller: tuple[str, str] = ("", ""),
    recall_available: bool = False,
    tokrim_path: Callable[[], str | None] | None = None,
) -> str:
    """Clean, compact, spill, and truncate a tool result according to its tool/group policy."""
    if tool_name == RECALL_TOOL:
        return text[:cap] if len(text) > cap else text

    compactable = is_compactable(tool_name, group)
    raw_len = len(text)

    if raw_len <= cap:
        if not compactable:
            return text
        cleaned = clean_noise(text)
        if tool_name == "shell" and len(cleaned) > SHELL_LOSSY_THRESHOLD:
            tkr = tokrim_path() if tokrim_path is not None else None
            tkr_out, tkr_used = _try_tokrim(cleaned, tool_name=tool_name, tkr_path=tkr, max_bytes=cap)
            if tkr_used and len(cleaned) - len(tkr_out) >= 200:
                compacted, was_lossy = tkr_out, True
            else:
                compacted, was_lossy = compact_format(cleaned, tool_name=tool_name, cap=cap, allow_lossy=True)
            if was_lossy and len(cleaned) - len(compacted) >= 200:
                spill = _safe_save(store, text, tool_name=tool_name, caller=caller)
                if spill is not None and recall_available:
                    note = (
                        f"\n[output compacted: {raw_len:,} -> {len(compacted):,} chars; full output saved "
                        f"(id: {spill.id}, {spill.total_lines:,} lines) — call "
                        f"{RECALL_TOOL}(id=\"{spill.id}\", ...)]"
                    )
                    if len(compacted) + len(note) <= cap:
                        return compacted + note
                return compacted
        return cleaned

    spill = _safe_save(store, text, tool_name=tool_name, caller=caller)

    def _footer(shown: int) -> str:
        if spill is not None and recall_available:
            return (
                f"\n[output compacted: {raw_len:,} -> {shown:,} chars; full output saved "
                f"(id: {spill.id}, {spill.total_lines:,} lines) — call "
                f"{RECALL_TOOL}(id=\"{spill.id}\", ...) to search, filter errors, or read line ranges]"
            )
        return f"\n[truncated {raw_len - shown:,} chars (showing head and tail of {raw_len:,} chars)]"

    max_footer_len = max(len(_footer(0)), len(_footer(cap)))
    if cap <= max_footer_len + 40:
        short_footer = "\n[truncated]"
        body_cap = max(0, cap - len(short_footer))
        return text[:body_cap] + short_footer

    body_cap = cap - max_footer_len
    if compactable:
        cleaned = clean_noise(text)
        tkr = tokrim_path() if tokrim_path is not None else None
        tkr_out, tkr_used = _try_tokrim(cleaned, tool_name=tool_name, tkr_path=tkr, max_bytes=body_cap)
        if tkr_used:
            candidate = tkr_out
        else:
            candidate, _ = compact_format(cleaned, tool_name=tool_name, cap=body_cap, allow_lossy=True)
        body = candidate if len(candidate) <= body_cap else smart_truncate(candidate, cap=body_cap, keep_errors=True)
    else:
        body = smart_truncate(text, cap=body_cap, keep_errors=False)

    return body + _footer(len(body))
