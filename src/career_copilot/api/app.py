"""FastAPI application factory and Uvicorn runner for standalone Career Copilot."""

from __future__ import annotations

import importlib.util
import inspect
import os
import socket
import threading
import webbrowser
from collections.abc import AsyncGenerator, Callable
from contextlib import aclosing, asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from career_copilot import __version__
from career_copilot.api.auth import BootstrapCodeStore, build_auth_dependency, load_api_token
from career_copilot.api.browser import can_auto_open_browser
from career_copilot.api.discovery_service import build_subprocess_daily_runner
from career_copilot.api.radar import ContinuousRadar
from career_copilot.api.routes_applications import (
    register_application_and_ops_routes,
    register_setup_and_web_routes,
)
from career_copilot.api.routes_discovery import register_discovery_routes
from career_copilot.api.routes_offers import raise_http_error, register_core_and_offer_routes
from career_copilot.api.runs_service import (
    DEFAULT_RUN_TIMEOUT_SECONDS,
    SubprocessTracker,
    reap_orphaned_runs_on_startup,
)
from career_copilot.api.schemas_discovery import AuthExchangeRequest, AuthExchangeResponse
from career_copilot.api.service import CareerApiService
from career_copilot.paths import TOKEN_FILENAME, default_data_dir

FASTAPI_AVAILABLE = importlib.util.find_spec("fastapi") is not None
_WEB_ROOT = Path(__file__).resolve().parent.parent / "web"

_DEFAULT_ALLOWED_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})

SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def _allowed_hosts() -> set[str]:
    allowed = set(_DEFAULT_ALLOWED_HOSTS)
    extra = os.getenv("CAREER_COPILOT_ALLOWED_HOSTS", "").strip()
    if extra:
        for part in extra.split(","):
            cleaned = part.strip().lower()
            if cleaned:
                allowed.add(cleaned)
                stripped = cleaned.strip("[]")
                if stripped:
                    allowed.add(stripped)
    return allowed


def _extract_host_name(raw_host: str | None) -> str:
    host = (raw_host or "").strip().lower()
    if not host:
        return ""
    if host.startswith("["):
        end = host.find("]")
        return host[: end + 1] if end != -1 else host
    return host.split(":", 1)[0]


_MAX_BODY_DEFAULT = 1 * 1024 * 1024
_MAX_BODY_EXCHANGE = 4 * 1024
_MAX_BODY_CV_IMPORT = 8 * 1024 * 1024


def _body_limit_for_path(path: str) -> int:
    if path == "/api/v1/auth/exchange":
        return _MAX_BODY_EXCHANGE
    if path == "/api/v1/cvs" or (
        path.startswith("/api/v1/cvs/") and not path.startswith("/api/v1/cvs/item/")
    ):
        return _MAX_BODY_CV_IMPORT
    return _MAX_BODY_DEFAULT


def _is_cross_origin_exchange(request: Any, allowed_hosts: set[str]) -> bool:
    sec_fetch = str(request.headers.get("sec-fetch-site") or "").strip().lower()
    if sec_fetch == "cross-site":
        return True
    origin = str(request.headers.get("origin") or "").strip()
    if origin:
        try:
            parsed_origin = urlsplit(origin)
        except ValueError:
            return True
        if (
            parsed_origin.scheme not in {"http", "https"}
            or parsed_origin.username is not None
            or parsed_origin.password is not None
        ):
            return True
        origin_host = (parsed_origin.hostname or "").strip().lower()
        normalized_allowed = {h.strip("[]") for h in allowed_hosts}
        if not origin_host or origin_host not in normalized_allowed:
            return True
    ctype = str(request.headers.get("content-type") or "").strip().lower()
    media_type = ctype.split(";", 1)[0].strip()
    return media_type != "application/json"


async def _read_bounded_body(request: Any, max_body: int) -> bool:
    """Read request stream up to ``max_body`` bytes without buffering unbounded payloads."""
    if hasattr(request, "_body"):
        return len(request._body) <= max_body
    chunks: list[bytes] = []
    total = 0
    async with aclosing(request.stream()) as stream:
        async for chunk in stream:
            total += len(chunk)
            if total > max_body:
                return False
            chunks.append(chunk)
    request._body = b"".join(chunks)
    return True


async def _guard_http_request(
    request: Any, allowed_hosts: set[str], json_response_cls: Any
) -> Any | None:
    host_name = _extract_host_name(request.headers.get("host"))
    if not host_name or host_name not in allowed_hosts:
        return json_response_cls(
            status_code=400,
            content={"detail": "En-tête Host non autorisé", "code": "invalid_host"},
            headers=SECURITY_HEADERS,
        )
    path = str(request.url.path or "")
    if path == "/api/v1/auth/exchange" and _is_cross_origin_exchange(request, allowed_hosts):
        return json_response_cls(
            status_code=403,
            content={"detail": "Origine ou Content-Type refusé", "code": "forbidden_origin"},
            headers=SECURITY_HEADERS,
        )
    max_body = _body_limit_for_path(path)
    cl_raw = request.headers.get("content-length")
    if cl_raw is not None:
        try:
            if int(cl_raw) > max_body:
                return json_response_cls(
                    status_code=413,
                    content={"detail": "Requête trop volumineuse", "code": "payload_too_large"},
                    headers=SECURITY_HEADERS,
                )
        except ValueError:
            return json_response_cls(
                status_code=400,
                content={"detail": "En-tête Content-Length invalide", "code": "invalid_length"},
                headers=SECURITY_HEADERS,
            )
    if request.method in {"POST", "PUT", "PATCH"} and not await _read_bounded_body(
        request, max_body
    ):
        return json_response_cls(
            status_code=413,
            content={"detail": "Requête trop volumineuse", "code": "payload_too_large"},
            headers=SECURITY_HEADERS,
        )
    return None


def register_routes(
    app: Any,
    service: CareerApiService,
    *,
    require_auth: Any,
    depends_fn: Any,
    http_exception_cls: type[Exception],
    html_response_cls: Any | None = None,
    response_cls: Any | None = None,
    json_response_cls: Any | None = None,
    bootstrap_codes: BootstrapCodeStore | None = None,
    api_token: str = "",
    radar: ContinuousRadar | None = None,
) -> None:
    """Bind all typed OpenAPI career routes onto a FastAPI-compatible app."""
    auth_dep = [depends_fn(require_auth)]
    register_core_and_offer_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        response_cls=response_cls,
        json_response_cls=json_response_cls,
    )
    register_application_and_ops_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        json_response_cls=json_response_cls,
    )
    register_discovery_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        radar=radar,
        response_cls=response_cls,
    )
    if bootstrap_codes is not None:

        @app.post(
            "/api/v1/auth/exchange",
            response_model=AuthExchangeResponse,
            tags=["auth"],
        )
        def exchange_bootstrap_code(payload: AuthExchangeRequest) -> AuthExchangeResponse:
            if not bootstrap_codes.exchange_code(payload.code):
                raise raise_http_error(
                    http_exception_cls,
                    status_code=401,
                    detail="Code d'amorçage invalide ou expiré",
                    code="invalid_bootstrap_code",
                )
            return AuthExchangeResponse(token=api_token)

    register_setup_and_web_routes(
        app,
        service,
        auth_dep=auth_dep,
        http_exception_cls=http_exception_cls,
        web_root=_WEB_ROOT,
        html_response_cls=html_response_cls,
        response_cls=response_cls,
    )


def create_app(
    *,
    data_dir: Path | str | None = None,
    profile_path: Path | str | None = None,
    token: str | None = None,
    token_file: Path | str | None = None,
    daily_runner: Callable[[int, bool], dict[str, Any] | None] | None = None,
    run_timeout_seconds: float = DEFAULT_RUN_TIMEOUT_SECONDS,
    enable_default_runners: bool = True,
    enable_radar: bool = False,
) -> Any:
    """Build a standalone FastAPI app (requires `uv sync` with fastapi)."""
    try:
        from fastapi import Depends, FastAPI, Header, HTTPException
        from fastapi.responses import HTMLResponse, JSONResponse, Response
        from fastapi.staticfiles import StaticFiles
    except ImportError as exc:
        raise RuntimeError(
            "FastAPI n'est pas installé dans cet environnement Python. "
            "Exécutez `uv sync` à la racine du projet."
        ) from exc

    resolved_data_dir = Path(data_dir) if data_dir is not None else default_data_dir()
    resolved_token_file = (
        Path(token_file) if token_file is not None else resolved_data_dir / TOKEN_FILENAME
    )
    token_settings = load_api_token(
        explicit_token=token,
        token_file=resolved_token_file,
    )
    proc_tracker = SubprocessTracker()
    resolved_daily_runner = daily_runner
    if resolved_daily_runner is None and enable_default_runners:
        resolved_daily_runner = build_subprocess_daily_runner(
            resolved_data_dir,
            timeout_seconds=run_timeout_seconds,
            proc_tracker=proc_tracker,
        )

    service = CareerApiService(
        data_dir=resolved_data_dir,
        profile_path=profile_path,
        daily_runner=resolved_daily_runner,
        run_timeout_seconds=run_timeout_seconds,
        on_run_timeout=proc_tracker.terminate_all,
    )
    radar = ContinuousRadar(service)
    bootstrap_store = BootstrapCodeStore()

    @asynccontextmanager
    async def _lifespan(_fastapi_app: Any) -> AsyncGenerator[None, None]:
        reap_orphaned_runs_on_startup(service.handle)
        if enable_radar:
            radar.start()
        try:
            yield
        finally:
            radar.stop()
            proc_tracker.terminate_all()
            service.wait_for_runs(timeout=2.0)

    app_kwargs: dict[str, Any] = {
        "title": "Career Copilot FR API",
        "version": __version__,
        "description": (
            "API locale zero-PII de gestion des offres, dossiers, candidatures, "
            "prospection SIRENE, radar continu, et profil."
        ),
        "lifespan": _lifespan,
    }
    if "telemetry" in inspect.signature(FastAPI.__init__).parameters:
        app_kwargs["telemetry"] = {
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
        }
    app = FastAPI(**app_kwargs)

    @app.middleware("http")
    async def _host_and_security_headers_middleware(request: Any, call_next: Any) -> Any:
        blocked = await _guard_http_request(request, _allowed_hosts(), JSONResponse)
        if blocked is not None:
            return blocked
        response = await call_next(request)
        for header_name, header_value in SECURITY_HEADERS.items():
            response.headers.setdefault(header_name, header_value)
        if str(request.url.path or "").startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(HTTPException)
    def _http_exception_handler(_request: Any, exc: Any) -> Any:
        code = str(getattr(exc, "code", "") or f"http_{exc.status_code}")
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail, "code": code},
            headers=getattr(exc, "headers", None),
        )

    require_auth = build_auth_dependency(
        token_settings.token,
        http_exception_cls=HTTPException,
        header_fn=Header,
    )
    register_routes(
        app,
        service,
        require_auth=require_auth,
        depends_fn=Depends,
        http_exception_cls=HTTPException,
        html_response_cls=HTMLResponse,
        response_cls=Response,
        json_response_cls=JSONResponse,
        bootstrap_codes=bootstrap_store,
        api_token=token_settings.token,
        radar=radar,
    )
    static_dir = _WEB_ROOT / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    app.state.career_service = service
    app.state.bootstrap_codes = bootstrap_store
    app.state.radar = radar
    return app


def _is_port_available(host: str, port: int) -> bool:
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    bind_host = host.strip("[]")
    try:
        with socket.socket(family, socket.SOCK_STREAM) as sock:
            sock.bind((bind_host, port))
        return True
    except OSError:
        return False


def _resolve_bind_port(host: str, requested_port: int, *, auto_port: bool = False) -> int:
    if _is_port_available(host, requested_port):
        return requested_port
    if auto_port:
        for candidate in range(requested_port + 1, requested_port + 21):
            if _is_port_available(host, candidate):
                return candidate
        raise SystemExit(
            f"Aucun port disponible trouvé entre {requested_port} et {requested_port + 20}."
        )
    raise SystemExit(
        f"Le port {requested_port} est déjà occupé sur {host} "
        f"(arrêtez l'ancien processus `career-copilot-api` ou utilisez `--port {requested_port + 1}`)."
    )


def run_server(
    *,
    data_dir: Path | str | None = None,
    open_browser: bool = False,
    port: int | None = None,
    auto_port: bool = False,
) -> None:
    """Console entrypoint `career-copilot-api` (binds 127.0.0.1:8765 by default)."""
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit(
            "Uvicorn n'est pas installé dans cet environnement. "
            "Exécutez `uv sync` à la racine du projet."
        ) from exc

    host = os.getenv("CAREER_COPILOT_HOST", "127.0.0.1").strip() or "127.0.0.1"
    requested_port = int(port if port is not None else os.getenv("CAREER_COPILOT_PORT", "8765"))
    chosen_port = _resolve_bind_port(host, requested_port, auto_port=auto_port)
    display_host = "127.0.0.1" if host in {"0.0.0.0", "::"} else host  # noqa: S104
    if chosen_port != requested_port:
        print(
            f"Port {requested_port} déjà occupé — démarrage sur http://{display_host}:{chosen_port}/",
            flush=True,
        )

    app = create_app(data_dir=data_dir, enable_radar=True)
    base_url = f"http://{display_host}:{chosen_port}/"
    browser_timer: threading.Timer | None = None
    if open_browser:
        if can_auto_open_browser():
            code = app.state.bootstrap_codes.mint_code(ttl_seconds=60.0)
            launch_url = f"{base_url}#code={code}"
            print(f"Career Copilot prêt sur {base_url}", flush=True)
            browser_timer = threading.Timer(0.6, webbrowser.open, args=(launch_url,))
            browser_timer.daemon = True
            browser_timer.start()
        else:
            print(
                f"Career Copilot prêt sur {base_url} "
                "(ouverture automatique du navigateur ignorée en mode non interactif)",
                flush=True,
            )
    try:
        uvicorn.run(app, host=host, port=chosen_port)
    finally:
        if browser_timer is not None:
            browser_timer.cancel()
