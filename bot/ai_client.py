"""Client IA distant à quota, avec secours déterministe si indisponible."""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import date
from pathlib import Path

import file_lock as fcntl
from private_storage import ensure_private_directory, protect_private_file, write_private_text
from runtime_hooks import get_ai_backends

ai_failover, gemini_api, openrouter_api = get_ai_backends()

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DATA_DIR = HERE / "data"
CACHE_FILE = DATA_DIR / "ai_cache.json"
USAGE_FILE = DATA_DIR / "ai_usage.json"
LOG = logging.getLogger("ai_client")

DEFAULT_MODEL = os.getenv("AI_DEFAULT_MODEL", "gemini-2.5-flash")
PROSE_MODEL = os.getenv("AI_PROSE_MODEL", DEFAULT_MODEL)


def _setting(name: str, default: str) -> str:
    if name in os.environ:
        return os.environ[name]
    for path in (HERE / ".env", REPO_ROOT / ".env"):
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith(name + "="):
                    return line.split("=", 1)[1].strip().strip("'\"")
        except OSError:
            continue
    return default


ALLOW_AI = _setting("AI_ENABLED", "0").strip().lower() in {"1", "true", "yes"} and _setting(
    "AI_ALLOW_PAID_API", "0"
).strip().lower() not in {"1", "true", "yes"}
try:
    MAX_CALLS_PER_DAY = max(0, min(int(_setting("AI_MAX_CALLS_PER_DAY", "100")), 500))
except ValueError:
    MAX_CALLS_PER_DAY = 0
ALLOW_PAID_API = False

ROUTE = _setting("AI_ROUTE", "hybrid").strip().lower() or "hybrid"

PROSE_TASKS = {"prose", "letter", "lm", "cover", "motivation", "cv"}
BULK_TASKS = {"bulk", "classify", "tag", "score", "summarize", "extract"}


def _reserve_call() -> bool:
    """Reserve a daily AI call slot atomically."""
    if getattr(ai_failover, "blocked", lambda: False)():
        return False
    try:
        ensure_private_directory(DATA_DIR)
        lock = USAGE_FILE.with_suffix(".lock")
        if lock.is_symlink():
            return False
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except (OSError, ValueError):
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    try:
        try:
            if USAGE_FILE.is_symlink():
                return False
            if USAGE_FILE.exists():
                protect_private_file(USAGE_FILE)
            usage = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            usage = {}
        except (OSError, ValueError):
            return False
        today = date.today().isoformat()
        try:
            count = int(usage.get("date") == today and usage.get("calls", 0) or 0)
            if count < 0:
                return False
        except (AttributeError, TypeError, ValueError, OverflowError):
            return False
        if count >= MAX_CALLS_PER_DAY:
            return False
        try:
            write_private_text(USAGE_FILE, json.dumps({"date": today, "calls": count + 1}))
        except (OSError, ValueError):
            return False
        return True
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def daily_quota_reached() -> bool:
    """Indique si le plafond quotidien local d'appels IA est atteint aujourd'hui."""
    if MAX_CALLS_PER_DAY <= 0:
        return False
    try:
        if USAGE_FILE.is_symlink():
            return False
        usage = json.loads(USAGE_FILE.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, ValueError, TypeError):
        return False
    if not isinstance(usage, dict) or usage.get("date") != date.today().isoformat():
        return False
    try:
        calls = int(usage.get("calls", 0) or 0)
    except (TypeError, ValueError, OverflowError):
        return False
    return calls >= MAX_CALLS_PER_DAY


def _load_cache() -> dict[str, str]:
    if CACHE_FILE.exists():
        try:
            if CACHE_FILE.is_symlink():
                return {}
            protect_private_file(CACHE_FILE)
            data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError, TypeError):
            return {}
    return {}


def _save_cache(cache: dict[str, str]) -> None:
    try:
        ensure_private_directory(DATA_DIR)
        if len(cache) > 500:
            keys = list(cache.keys())[-500:]
            cache = {k: cache[k] for k in keys}
        write_private_text(CACHE_FILE, json.dumps(cache, ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError) as exc:
        LOG.warning("Échec écriture cache IA (%s)", type(exc).__name__)


def compact_prompt(prompt: str) -> str:
    """Compacte les espaces et sauts de ligne redondants sans perte sémantique."""
    if not prompt:
        return ""
    lines = [line.rstrip() for line in prompt.strip().splitlines()]
    out: list[str] = []
    blank = False
    for line in lines:
        if not line:
            if not blank:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out)


def _cache_key(prompt: str, model: str) -> str:
    return hashlib.sha256(f"{model}:{compact_prompt(prompt)}".encode()).hexdigest()[:24]


def _route_order(task: str) -> list[str]:
    del task
    # La route locale reste stricte : aucune sortie distante implicite.
    if ROUTE == "local":
        return []
    backends: list[str] = []
    if ROUTE in {"hybrid", "gemini"} and gemini_api.enabled():
        backends.append("gemini")
    if ROUTE in {"hybrid", "openrouter"} and openrouter_api.enabled():
        backends.append("openrouter")
    return backends


def ask_ai(
    prompt: str,
    model: str = DEFAULT_MODEL,
    use_cache: bool = True,
    timeout: int = 30,
    fallback_model: str | None = None,
    task: str = "bulk",
    local_model: str | None = None,
) -> str | None:
    """Interroge les fournisseurs IA configurés (Gemini / OpenRouter).

    Renvoie le texte généré ou None si l'IA est désactivée ou indisponible.
    """
    del fallback_model, local_model
    if (
        not prompt
        or len(prompt) > 12000
        or ROUTE == "local"
        or os.environ.get("DISABLE_AI", "").strip().lower() in {"1", "true", "yes"}
        or not ALLOW_AI
    ):
        return None
    backends = _route_order(task)
    if not backends:
        return None
    cache_model = f"v2|{model}|{task}|{ROUTE}|{backends}|{gemini_api.MODEL}|{openrouter_api.MODEL}"
    key = _cache_key(prompt, cache_model)
    if use_cache:
        cache = _load_cache()
        if key in cache:
            return cache[key]

    res = None
    used = None
    for backend in backends:
        if backend == "gemini":
            res = gemini_api.ask(prompt, _reserve_call, timeout=timeout)
            used = "gemini" if res else used
        elif backend == "openrouter":
            res = openrouter_api.ask(prompt, _reserve_call, timeout=timeout)
            used = "openrouter" if res else used
        if res:
            break

    if res and use_cache and used == backends[0]:
        cache = _load_cache()
        cache[key] = res
        _save_cache(cache)
    if res:
        LOG.info("ask_ai ok via=%s task=%s chars=%s", used, task, len(res))
    return res


def status() -> dict[str, object]:
    return {
        "allow_ai": ALLOW_AI,
        "route": ROUTE,
        "local_up": False,
        "ai_blocked": ai_failover.blocked(),
        "ai_state": ai_failover.state(),
        "max_calls_per_day": MAX_CALLS_PER_DAY,
        "default_model": DEFAULT_MODEL,
        "prose_model": PROSE_MODEL,
    }
