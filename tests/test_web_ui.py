"""Security, CSP, OpenAPI parity, and bundle integrity tests for Career Copilot v4 Web UI."""

from __future__ import annotations

import re
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from career_copilot.api.app import create_app, register_routes
from career_copilot.api.auth import BootstrapCodeStore, build_auth_dependency
from career_copilot.api.service import CareerApiService
from career_copilot.profile import build_example_profile_v2, save_profile_payload

JOB_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_SRC = JOB_ROOT / "frontend" / "src"
WEB_ROOT = JOB_ROOT / "src" / "career_copilot" / "web"

FORBIDDEN_XSS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"dangerouslySet" + r"InnerHTML"), "dangerouslySetInnerHTML interdit"),
    (re.compile(r"\binner" + r"HTML\b"), "innerHTML interdit"),
    (re.compile(r"\bouter" + r"HTML\b"), "outerHTML interdit"),
    (re.compile(r"\binsertAdjacent" + r"HTML\b"), "insertAdjacentHTML interdit"),
    (re.compile(r"\beval\s*\("), "eval() interdit"),
    (re.compile(r"\bnew\s+Function\s*\("), "new Function() interdit"),
    (re.compile(r"\bdocument\.write\s*\("), "document.write() interdit"),
    (re.compile(r"style=\{\{"), "style inline JSX interdit (CSP style-src 'self')"),
    (re.compile(r"javascript\s*:", re.IGNORECASE), "URI javascript: interdit"),
    (
        re.compile(r"@ts-(?:ignore|nocheck|expect-error)\b"),
        "directive @ts-ignore/nocheck interdite",
    ),
    (re.compile(r"(?:eslint-disable|biome-ignore)\b"), "contournement linter JS/TS interdit"),
)

FORBIDDEN_EXTERNAL_REFS: tuple[str, ...] = (
    "/home/",
    "/Users/",
    "Sites-" + "commerces",
    "server-" + "bots",
    "bot_" + "units",
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
)

_API_CALL_RE = re.compile(
    r"""(?:apiRequest(?:<[^>]+>)?|openProtectedPdf|fetch)\(\s*(?:"(/api/v1/[^"?]+)|`(/api/v1/[^`?]+))""",
)
_TEMPLATE_PARAM_RE = re.compile(r"\$\{[^}]+\}")
_ROUTE_PARAM_RE = re.compile(r"\{[^}]+\}")


class _StubHTTPException(Exception):
    def __init__(
        self, status_code: int, detail: str, headers: dict[str, str] | None = None
    ) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.headers = headers or {}


class _StubApp:
    def __init__(self) -> None:
        self.routes: set[str] = set()

    def _reg(self, path: str):
        def decorator(fn: Any) -> Any:
            self.routes.add(path)
            return fn

        return decorator

    def get(self, path: str, **_kwargs: Any):
        return self._reg(path)

    def post(self, path: str, **_kwargs: Any):
        return self._reg(path)

    def put(self, path: str, **_kwargs: Any):
        return self._reg(path)

    def patch(self, path: str, **_kwargs: Any):
        return self._reg(path)

    def delete(self, path: str, **_kwargs: Any):
        return self._reg(path)


class _HtmlInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stylesheets: list[str] = []
        self.scripts: list[str] = []
        self.inline_script_or_style: list[str] = []
        self._in_tag: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        if tag == "link" and attr_map.get("rel") == "stylesheet" and attr_map.get("href"):
            self.stylesheets.append(str(attr_map["href"]))
        elif tag == "script":
            if attr_map.get("src"):
                self.scripts.append(str(attr_map["src"]))
            else:
                self._in_tag = "script"
        elif tag == "style":
            self._in_tag = "style"
        if "style" in attr_map:
            self.inline_script_or_style.append(f"style attr on <{tag}>")

    def handle_data(self, data: str) -> None:
        if self._in_tag and data.strip():
            self.inline_script_or_style.append(f"inline <{self._in_tag}>")

    def handle_endtag(self, tag: str) -> None:
        if self._in_tag == tag:
            self._in_tag = None


class WebUiIntegrityTest(unittest.TestCase):
    def test_built_bundle_and_csp_clean_index_exist(self) -> None:
        index_path = WEB_ROOT / "templates" / "index.html"
        self.assertTrue(index_path.is_file(), "index.html Vite manquant")
        assets_dir = WEB_ROOT / "static" / "assets"
        self.assertTrue(assets_dir.is_dir(), "static/assets/ manquant")
        self.assertTrue(list(assets_dir.glob("index-*.js")), "Bundle JS Vite manquant")
        self.assertTrue(list(assets_dir.glob("index-*.css")), "Bundle CSS Vite manquant")
        self.assertTrue(list(assets_dir.glob("*.woff2")), "Polices locales .woff2 manquantes")

        inspector = _HtmlInspector()
        inspector.feed(index_path.read_text(encoding="utf-8"))
        self.assertEqual(inspector.inline_script_or_style, [])
        self.assertTrue(inspector.scripts)
        self.assertTrue(inspector.stylesheets)
        for src in inspector.scripts + inspector.stylesheets:
            self.assertTrue(src.startswith("/static/assets/"), f"Asset hors /static/assets/: {src}")

    def test_icon_paths_use_vite_base_url_and_preserve_fastapi_template(self) -> None:
        source_html = (JOB_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
        for icon_ref in (
            "%BASE_URL%icon.svg",
            "%BASE_URL%icon-192.png",
            "%BASE_URL%apple-touch-icon.png",
        ):
            self.assertIn(icon_ref, source_html)
        self.assertNotIn("/static/icon", source_html)

        built_html = (WEB_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
        for expected in (
            "/manifest.webmanifest",
            "/static/icon.svg",
            "/static/icon-192.png",
            "/static/apple-touch-icon.png",
        ):
            self.assertIn(expected, built_html)

    def test_frontend_sources_zero_xss_zero_inline_style_zero_cdn_and_modular(self) -> None:
        self.assertTrue(FRONTEND_SRC.is_dir())
        files = [
            p
            for p in FRONTEND_SRC.rglob("*")
            if p.is_file() and p.suffix in {".ts", ".tsx", ".css"}
        ]
        self.assertTrue(files)
        for path in files:
            content = path.read_text(encoding="utf-8")
            rel = path.relative_to(JOB_ROOT)
            if path.suffix in {".ts", ".tsx"}:
                self.assertLess(len(content.splitlines()), 450, f"{rel} dépasse 450 lignes")
            for pattern, label in FORBIDDEN_XSS_PATTERNS:
                self.assertIsNone(pattern.search(content), f"{label} dans {rel}")
            for marker in FORBIDDEN_EXTERNAL_REFS:
                self.assertNotIn(marker, content, f"Référence interdite {marker!r} dans {rel}")

    def test_frontend_api_routes_match_backend_openapi_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            svc = CareerApiService(data_dir=Path(tmp))
            stub = _StubApp()
            dep = build_auth_dependency("x" * 40, http_exception_cls=_StubHTTPException)
            register_routes(
                stub,
                svc,
                require_auth=dep,
                depends_fn=lambda f: f,
                http_exception_cls=_StubHTTPException,
                bootstrap_codes=BootstrapCodeStore(),
                api_token="x" * 40,
            )
            normalized_backend = {_ROUTE_PARAM_RE.sub("{}", route) for route in stub.routes}

            api_ts = (FRONTEND_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
            called_paths = set()
            for match in _API_CALL_RE.finditer(api_ts):
                raw = match.group(1) or match.group(2)
                called_paths.add(_TEMPLATE_PARAM_RE.sub("{}", raw))
            self.assertTrue(called_paths)
            for path in called_paths:
                self.assertIn(path, normalized_backend, f"Route API inconnue dans api.ts : {path}")

    def test_http_serves_index_and_assets_with_strict_csp_headers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            save_profile_payload(
                build_example_profile_v2(cities=("lyon",)),
                path=data_dir / "candidate-profile.json",
            )
            app = create_app(data_dir=data_dir, token="z" * 40)
            client = TestClient(app)
            root_resp = client.get("/")
            self.assertEqual(root_resp.status_code, 200)
            csp = root_resp.headers.get("Content-Security-Policy", "")
            self.assertIn("script-src 'self'", csp)
            self.assertIn("style-src 'self'", csp)
            self.assertIn("font-src 'self'", csp)

            inspector = _HtmlInspector()
            inspector.feed(root_resp.text)
            for asset_url in inspector.scripts + inspector.stylesheets:
                asset_resp = client.get(asset_url)
                self.assertEqual(asset_resp.status_code, 200, f"Asset introuvable : {asset_url}")

    def test_auth_gate_unlock_button_never_blocks_browser_autofill(self) -> None:
        auth_gate_src = (FRONTEND_SRC / "components" / "AuthGate.tsx").read_text(encoding="utf-8")
        self.assertIn("disabled={busy}", auth_gate_src)
        self.assertNotIn("tokenInput.trim().length", auth_gate_src)
        self.assertIn('autoComplete="current-password"', auth_gate_src)
        self.assertIn("inputRef.current?.value", auth_gate_src)
