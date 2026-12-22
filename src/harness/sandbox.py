"""Optional OS-level shell sandbox for `ToolRunner._shell`.

Controlled by `ZEN_SHELL_SANDBOX`:
- `off` (default): run commands directly (judgment-based `write_guard` still applies).
- `auto`: use the strongest OS containment available on this host (`bwrap` on Linux for
  full read-only root + writable allowlist + read-only overlays + tmpfs-masked private
  folders; Windows Job Object on Windows for atomic process-tree termination on timeout
  or exit), falling back cleanly if Bubblewrap cannot start on the host.
- `bwrap`: require Linux Bubblewrap (`bwrap`); refuse to run if unavailable.
- `require`: require an OS filesystem sandbox (`bwrap`); refuse to run if unavailable.

Set `ZEN_SHELL_SANDBOX_NET=0` to also pass `--unshare-net` and mask `/run` (blocking host
Unix-domain service sockets such as Docker) under Bubblewrap.
"""

from __future__ import annotations

import asyncio
import ctypes
import logging
import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .allowed_folders import Folders

log = logging.getLogger(__name__)

MODES = ("off", "auto", "require", "bwrap")


class SandboxError(RuntimeError):
    """Raised when an OS sandbox is required (`require` / `bwrap`) or an invariant cannot be enforced."""


def sandbox_mode_from_env() -> str:
    raw = os.environ.get("ZEN_SHELL_SANDBOX", "").strip().lower()
    if not raw:
        return "off"
    if raw not in MODES:
        raise ValueError(f"Invalid ZEN_SHELL_SANDBOX={raw!r}; expected one of {', '.join(MODES)}")
    return raw


def unshare_net_from_env() -> bool:
    return os.environ.get("ZEN_SHELL_SANDBOX_NET", "1").strip().lower() in ("0", "false", "no", "off")


def _is_under(child: Path, parent: Path) -> bool:
    try:
        child.resolve(strict=False).relative_to(parent.resolve(strict=False))
        return True
    except ValueError:
        return False


def bwrap_argv(
    command: str,
    *,
    cwd: Path,
    writable: list[Path],
    read_only: list[Path],
    private: list[Path],
    bwrap_bin: str = "bwrap",
    unshare_net: bool = False,
) -> list[str]:
    """Build a Bubblewrap (`bwrap`) argument vector that mounts `/` read-only, bind-mounts
    `writable` folders read-write first, overlays `read_only` folders second (preserving
    nested Read-Only exclusions inside writable parents), and masks every private harness
    folder (`vault-settings/`, `vault-ledger/`, etc.) last with an empty `tmpfs`.

    Fails closed (`SandboxError`) if an absent private path lies beneath a writable ancestor,
    since skipping the mask would allow the shell to create and persist files there.
    """
    argv: list[str] = [
        bwrap_bin,
        "--unshare-pid",
        "--die-with-parent",
        "--new-session",
    ]
    if unshare_net:
        argv.append("--unshare-net")
    argv += [
        "--ro-bind", "/", "/",
        "--dev", "/dev",
        "--proc", "/proc",
        "--tmpfs", "/tmp",
    ]
    if unshare_net:
        # Mask `/run` so host Unix-domain sockets (e.g. Docker daemon) are not reachable.
        argv += ["--tmpfs", "/run"]

    # 1. Writable folders first (cwd + Full Access roots)
    writable_paths: list[Path] = []
    seen_rw: set[str] = set()
    for p in [cwd, *writable]:
        s = str(p)
        if s not in seen_rw and p.exists():
            seen_rw.add(s)
            writable_paths.append(p)
            argv += ["--bind", s, s]

    # 2. Read-only folders second so nested Read-Only folders override writable parents
    seen_ro: set[str] = set()
    for p in read_only:
        s = str(p)
        if s not in seen_ro and p.exists():
            seen_ro.add(s)
            argv += ["--ro-bind", s, s]

    # 3. Private harness folders last: mask with empty tmpfs; fail closed if absent under a writable parent
    seen_priv: set[str] = set()
    for p in private:
        s = str(p)
        if s in seen_priv:
            continue
        seen_priv.add(s)
        if p.exists():
            argv += ["--tmpfs", s]
        elif any(_is_under(p, w) for w in writable_paths):
            raise SandboxError(f"Private folder {p} is absent beneath a writable ancestor and cannot be masked safely.")

    argv += ["--chdir", str(cwd), "/bin/sh", "-c", command]
    return argv


class _WindowsJob:
    """Minimal Windows Job Object with `KILL_ON_JOB_CLOSE` so closing the handle kills the
    entire process tree spawned by `cmd.exe` (preventing orphan children on timeout or cancel)."""

    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001

    def __init__(self) -> None:
        self._handle: int | None = None
        if sys.platform != "win32":
            return
        try:
            k32 = _win_kernel32()
            h = k32.CreateJobObjectW(None, None)
            if not h:
                return
            info = _JobObjectExtendedLimitInfo()
            info.BasicLimitInformation.LimitFlags = self._JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            ok = k32.SetInformationJobObject(
                h,
                self._JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
                ctypes.byref(info),
                ctypes.sizeof(info),
            )
            if not ok:
                k32.CloseHandle(h)
                return
            self._handle = h
        except Exception:  # noqa: BLE001
            self._handle = None

    def assign(self, pid: int) -> bool:
        if not self._handle or sys.platform != "win32":
            return False
        k32 = _win_kernel32()
        proc = k32.OpenProcess(self._PROCESS_SET_QUOTA | self._PROCESS_TERMINATE, False, pid)
        if not proc:
            return False
        try:
            return bool(k32.AssignProcessToJobObject(self._handle, proc))
        finally:
            k32.CloseHandle(proc)

    def close(self) -> None:
        if self._handle and sys.platform == "win32":
            try:
                _win_kernel32().CloseHandle(self._handle)
            finally:
                self._handle = None


if sys.platform == "win32":
    from ctypes import wintypes

    _kernel32_configured = False

    def _win_kernel32():
        global _kernel32_configured
        k32 = ctypes.windll.kernel32
        if not _kernel32_configured:
            k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
            k32.CreateJobObjectW.restype = wintypes.HANDLE
            k32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
            k32.SetInformationJobObject.restype = wintypes.BOOL
            k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            k32.OpenProcess.restype = wintypes.HANDLE
            k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
            k32.AssignProcessToJobObject.restype = wintypes.BOOL
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            k32.CloseHandle.restype = wintypes.BOOL
            _kernel32_configured = True
        return k32

    class _IoCounters(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JobObjectBasicLimitInfo(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", ctypes.c_uint32),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.c_uint32),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.c_uint32),
            ("SchedulingClass", ctypes.c_uint32),
        ]

    class _JobObjectExtendedLimitInfo(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JobObjectBasicLimitInfo),
            ("IoInfo", _IoCounters),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]


async def _communicate_or_kill(proc: asyncio.subprocess.Process, timeout: float) -> tuple[str, int | None]:
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return out.decode("utf-8", errors="replace"), proc.returncode
    except (asyncio.TimeoutError, asyncio.CancelledError):
        proc.kill()
        await proc.wait()
        raise


class ShellSandbox:
    """Executes shell commands under the configured OS containment layer."""

    def __init__(
        self,
        folders: Callable[[], Folders],
        *,
        mode: str | None = None,
        unshare_net: bool | None = None,
        bwrap_bin: str | None = None,
        platform: str | None = None,
    ) -> None:
        self.folders = folders
        if mode is None:
            self.mode = sandbox_mode_from_env()
        else:
            m = mode.strip().lower()
            if m not in MODES:
                raise ValueError(f"Invalid sandbox mode {mode!r}; expected one of {', '.join(MODES)}")
            self.mode = m
        self.unshare_net = unshare_net_from_env() if unshare_net is None else unshare_net
        self.platform = platform or sys.platform
        self._bwrap = bwrap_bin if bwrap_bin is not None else (shutil.which("bwrap") if self.platform.startswith("linux") else None)
        self._bwrap_disabled = False

    @property
    def backend(self) -> str:
        if self.mode == "off":
            return "none"
        if self.platform.startswith("linux") and self._bwrap and not self._bwrap_disabled:
            return "bwrap"
        if self.mode == "auto" and self.platform == "win32":
            return "job-object"
        return "none"

    def status(self) -> dict[str, Any]:
        b = self.backend
        return {
            "mode": self.mode,
            "backend": b,
            "active": b != "none",
            "fs_isolated": b == "bwrap",
            "net_isolated": b == "bwrap" and self.unshare_net,
        }

    async def run(self, command: str, *, cwd: Path, env: dict[str, str], timeout: float) -> tuple[str, int | None]:
        b = self.backend
        if self.mode in ("require", "bwrap") and b != "bwrap":
            raise SandboxError(
                f"ZEN_SHELL_SANDBOX={self.mode!r} requires Linux Bubblewrap (bwrap), "
                f"which is not available on {self.platform}."
            )
        if b == "bwrap":
            f = self.folders()
            argv = bwrap_argv(
                command,
                cwd=cwd,
                writable=list(f.full),
                read_only=list(f.read_only),
                private=list(f.private),
                bwrap_bin=self._bwrap or "bwrap",
                unshare_net=self.unshare_net,
            )
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv,
                    cwd=cwd,
                    env=env,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT,
                )
            except OSError as e:
                if self.mode == "auto":
                    log.warning("bwrap failed to start (%s); falling back to unsandboxed shell", type(e).__name__)
                    self._bwrap_disabled = True
                else:
                    raise SandboxError(f"bwrap failed to start: {e}") from None
            else:
                return await _communicate_or_kill(proc, timeout)

        proc = await asyncio.create_subprocess_shell(
            command,
            cwd=cwd,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        job = _WindowsJob() if b == "job-object" else None
        if job is not None and not job.assign(proc.pid):
            log.warning("Windows Job Object assignment failed for pid %s", proc.pid)
        try:
            return await _communicate_or_kill(proc, timeout)
        finally:
            if job is not None:
                job.close()
