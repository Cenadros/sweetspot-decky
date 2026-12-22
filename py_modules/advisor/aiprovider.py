"""Optional AI research: consent and providers, kept apart from the optimizer (docs/PLAN_OPTIMIZACION.es.md, U3).

The research is experimental and off by default. The player turns it on in Advanced settings after reading what is sent
and that it uses their own account and quota. Turning it on sends nothing; it only runs when asked, on one game. Its
result is a proposal that goes through the same checks and the same explicit apply as any other, and the core never
needs it: no provider, no consent or no network leave every other capability as it was.

This module has no Decky or network code. A provider is anything with the `Provider` shape; only Claude Code exists
today. The consent lives in one JSON file that the caller names, so the tests use temporary directories.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Callable, Protocol

# What the consent dialog says. Raise it when the dialog promises something new (other data sent, another provider):
# an older consent then no longer counts and the player is asked again.
CONSENT_VERSION = 1
DEFAULT_PROVIDER = "claude_code"


class Cancelled(Exception):
    """The research was cancelled or the consent revoked before the provider could start."""


class Gate:
    """One research's stop switch. Starting the provider (or saving its answer) and stopping take the same lock, so once
    stop() returns nothing more is started or saved for that research, whichever thread does it."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stopped = False

    def stop(self) -> None:
        with self._lock:
            self._stopped = True

    @property
    def stopped(self) -> bool:
        return self._stopped

    def unless_stopped(self, fn):
        """Run fn() only if not stopped, holding the lock so stop() waits for it to finish."""
        with self._lock:
            if self._stopped:
                raise Cancelled()
            return fn()


class Provider(Protocol):
    id: str
    name: str

    def available(self, home: str) -> bool:
        """Installed and usable on this device, without any network request."""

    def run(self, request: dict, home: str, gate: Gate) -> dict:
        """Research one game. `request` is exactly what may be sent (advisor.research.payload). The provider starts its
        work through gate.unless_stopped and stops as soon as gate.stopped is true."""


class ClaudeCode:
    """The player's own Claude Code CLI, limited to web search (advisor.research)."""
    id = "claude_code"
    name = "Claude Code"

    def available(self, home: str) -> bool:
        from . import research
        return bool(research.claude_bin(home))

    def run(self, request: dict, home: str, gate: Gate) -> dict:
        from . import research
        return research.run(request, home, gate)


PROVIDERS: dict[str, Provider] = {ClaudeCode.id: ClaudeCode()}


def provider(pid: str | None) -> Provider | None:
    return PROVIDERS.get(pid or DEFAULT_PROVIDER)


# Known provider answers, so the panel can say what to do instead of only "try again" (matched on the text it printed)
_ERRORS = (
    ("not_signed_in", ("not logged in", "/login", "please log in", "authentication", "unauthorized", "invalid api key")),
    ("quota", ("usage limit", "rate limit", "quota", "credit balance", "limit reached", "overloaded")),
    ("offline", ("enotfound", "econnrefused", "network", "getaddrinfo", "connection error", "unable to connect",
                 "timed out connecting")),
)


def classify_error(message: str) -> str:
    low = (message or "").lower()
    for code, needles in _ERRORS:
        if any(n in low for n in needles):
            return code
    return "provider_error"


# ------------------------------------------------------------------ consent

def load(path: Path) -> dict:
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


_LOCK = threading.RLock()  # a research thread counts its run while the player may be revoking


def _save(path: Path, data: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def enabled(data: dict) -> bool:
    """On only with a consent given for the dialog as it is now. Nothing else turns it on (not the old marker)."""
    return bool(data.get("enabled") and data.get("consent_version") == CONSENT_VERSION
                and data.get("provider") in PROVIDERS)


def migrate(path: Path, legacy_marker: Path) -> dict:
    """The hidden `ia_local` file of development builds is only noted, never taken as consent."""
    with _LOCK:
        data = load(path)
        if Path(legacy_marker).exists() and not data.get("legacy_marker"):
            data["legacy_marker"] = True
            data.setdefault("enabled", False)
            _save(path, data)
        return data


def grant(path: Path, consent_version: int, pid: str = DEFAULT_PROVIDER, now: Callable[[], float] = time.time) -> dict:
    """The player accepted the dialog. Only stores the choice: nothing is sent or started here."""
    if consent_version != CONSENT_VERSION:
        raise ValueError("stale_consent")
    if pid not in PROVIDERS:
        raise ValueError("unknown_provider")
    with _LOCK:
        data = load(path)
        data.update(enabled=True, consent_version=CONSENT_VERSION, provider=pid, granted_at=int(now()),
                    generation=int(data.get("generation") or 0) + 1)
        data.pop("revoked_at", None)
        _save(path, data)
        return data


def revoke(path: Path, now: Callable[[], float] = time.time) -> dict:
    with _LOCK:
        data = load(path)
        data.update(enabled=False, revoked_at=int(now()), generation=int(data.get("generation") or 0) + 1)
        _save(path, data)
        return data


def close_legacy_notice(path: Path) -> dict:
    with _LOCK:
        data = load(path)
        data["legacy_notice_closed"] = True
        _save(path, data)
        return data


def count_run(path: Path) -> None:
    with _LOCK:
        data = load(path)
        data["runs"] = int(data.get("runs") or 0) + 1
        _save(path, data)


def state(data: dict, home: str, running: int = 0) -> dict:
    """What Advanced settings shows. Checking the provider never touches the network."""
    pid = data.get("provider") or DEFAULT_PROVIDER
    p = provider(pid)
    on = enabled(data)
    return {
        "enabled": on,
        "experimental": True,
        "consent_version": CONSENT_VERSION,
        "stale_consent": bool(data.get("enabled") and not on),  # accepted an older dialog: ask again
        "provider": pid if p else None,
        "provider_name": p.name if p else None,
        "provider_available": bool(p and p.available(home)),
        "granted_at": data.get("granted_at") if on else None,
        "runs": int(data.get("runs") or 0),
        "running": running,
        "legacy_marker": bool(data.get("legacy_marker")),
        # The notice about the old switch: until the player turns the research on or closes the notice
        "legacy_notice": bool(data.get("legacy_marker") and not on and not data.get("legacy_notice_closed")),
    }


def current(path: Path, generation) -> bool:
    """Still the same consent a research started under: not revoked, and not revoked and given again since."""
    data = load(path)
    return enabled(data) and data.get("generation") == generation


def may_run(data: dict, home: str) -> str | None:
    """None when a research may start; otherwise the reason it may not (checked by the backend, not only the UI)."""
    if not enabled(data):
        return "no_consent"
    p = provider(data.get("provider"))
    if not p or not p.available(home):
        return "no_provider"
    return None
