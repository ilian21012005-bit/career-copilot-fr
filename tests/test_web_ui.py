"""Static, security, structure, and OpenAPI route parity tests for Career Copilot web UI."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from career_copilot.api.app import register_routes
from career_copilot.api.auth import build_auth_dependency
from career_copilot.api.service import CareerApiService

JOB_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = JOB_ROOT / "src" / "career_copilot" / "web"

EXPECTED_WEB_FILES: dict[str, int] = {
    "templates/index.html": 260,
    "static/css/app.css": 350,
    "static/js/dom.js": 160,
    "static/js/api.js": 260,
    "static/js/views_offers.js": 320,
    "static/js/views_ops.js": 320,
    "static/js/views_setup.js": 320,
    "static/js/app.js": 260,
}

# Constructed via concatenation to keep this test file clean for zero-PII export scanning.
FORBIDDEN_XSS_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\binner" + r"HTML\b"), "innerHTML interdit"),
    (re.compile(r"\bouter" + r"HTML\b"), "outerHTML interdit"),
    (re.compile(r"\binsertAdjacent" + r"HTML\b"), "insertAdjacentHTML interdit"),
    (re.compile(r"\beval\s*\("), "eval() interdit"),
    (re.compile(r"\bnew\s+Function\s*\("), "new Function() interdit"),
    (re.compile(r"\bdocument\.write\s*\("), "document.write() interdit"),
    (re.compile(r"\bon[a-z]+\s*="), "attribut HTML inline on*= interdit"),
    (re.compile(r"javascript\s*:", re.IGNORECASE), "URI javascript: interdit"),
)

FORBIDDEN_PII_AND_COUPLING: tuple[str, ...] = (
    "/home/",
    "/Users/",
    "Sites-" + "commerces",
    "server-" + "bots",
    "bot_" + "units",
    "fonts.googleapis.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
)

_RELATIVE_IMPORT_RE = re.compile(r"""from\s+["'](\./[^"']+\.js)["']""")
_API_CALL_RE = re.compile(
    r"""api(?:Blob)?Request\(\s*(?:"([^"]+)"|`([^`]+)`)(?:\s*,\s*\{([^}]*)\})?""",
    re.DOTALL,
)
_METHOD_RE = re.compile(r"""method\s*:\s*["'](GET|POST|PUT|PATCH|DELETE)["']""")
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
        self.routes: set[tuple[str, str]] = set()

    def _reg(self, method: str, path: str):
        def decorator(fn: Any) -> Any:
            self.routes.add((method, path))
            return fn

        return decorator

    def get(self, path: str, **_kwargs: Any):
        return self._reg("GET", path)

    def post(self, path: str, **_kwargs: Any):
        return self._reg("POST", path)

    def put(self, path: str, **_kwargs: Any):
        return self._reg("PUT", path)

    def patch(self, path: str, **_kwargs: Any):
        return self._reg("PATCH", path)

    def delete(self, path: str, **_kwargs: Any):
        return self._reg("DELETE", path)


class _HtmlInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.tags: list[str] = []
        self.ids: list[str] = []
        self.stylesheets: list[str] = []
        self.module_scripts: list[str] = []
        self.html_lang: str | None = None
        self.inline_handlers: list[str] = []
        self.inline_styles: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.tags.append(tag)
        attr_map = dict(attrs)
        if tag == "html":
            self.html_lang = attr_map.get("lang")
        if "id" in attr_map and attr_map["id"]:
            self.ids.append(attr_map["id"])
        if tag == "link" and attr_map.get("rel") == "stylesheet" and attr_map.get("href"):
            self.stylesheets.append(attr_map["href"] or "")
        if tag == "script" and attr_map.get("type") == "module" and attr_map.get("src"):
            self.module_scripts.append(attr_map["src"] or "")
        for key in attr_map:
            if key.lower().startswith("on"):
                self.inline_handlers.append(f"<{tag} {key}=...>")
            if key.lower() == "style":
                self.inline_styles.append(f"<{tag} style=...>")


class WebUiIntegrityTest(unittest.TestCase):
    def test_all_web_files_exist_and_respect_line_budgets(self) -> None:
        for rel_path, budget in EXPECTED_WEB_FILES.items():
            full_path = WEB_ROOT / rel_path
            self.assertTrue(full_path.is_file(), f"Fichier web manquant : {rel_path}")
            lines = len(full_path.read_text(encoding="utf-8").splitlines())
            self.assertLess(lines, 400, f"{rel_path} dépasse 400 lignes ({lines})")
            self.assertLess(lines, budget, f"{rel_path} dépasse son budget de {budget} L ({lines})")

        all_web_files = [p for p in WEB_ROOT.rglob("*") if p.is_file()]
        for path in all_web_files:
            lines = len(path.read_text(encoding="utf-8").splitlines())
            self.assertLess(
                lines, 400, f"{path.relative_to(WEB_ROOT)} dépasse 400 lignes ({lines})"
            )

    def test_zero_xss_sinks_zero_pii_and_zero_external_couplings(self) -> None:
        all_web_files = sorted(p for p in WEB_ROOT.rglob("*") if p.is_file())
        for path in all_web_files:
            rel_path = str(path.relative_to(WEB_ROOT))
            content = path.read_text(encoding="utf-8")
            for pattern, reason in FORBIDDEN_XSS_PATTERNS:
                self.assertIsNone(
                    pattern.search(content),
                    f"{reason} détecté dans {rel_path}",
                )
            if path.suffix in {".html", ".js"}:
                self.assertIsNone(
                    re.search(r"""\bstyle\s*:|\bstyle\s*=|\.style\.""", content),
                    f"CSS inline interdit (CSP style-src 'self') dans {rel_path}",
                )
            lowered = content.lower()
            for forbidden in FORBIDDEN_PII_AND_COUPLING:
                self.assertNotIn(
                    forbidden.lower(),
                    lowered,
                    f"Chaîne interdite ({forbidden}) détectée dans {rel_path}",
                )
        views_ops_js = (WEB_ROOT / "static" / "js" / "views_ops.js").read_text(encoding="utf-8")
        self.assertIn("bar-progress", views_ops_js)
        self.assertIn('"progress"', views_ops_js)

    def test_html_structure_landmarks_assets_and_unique_ids(self) -> None:
        html_text = (WEB_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertTrue(html_text.lstrip().lower().startswith("<!doctype html>"))

        inspector = _HtmlInspector()
        inspector.feed(html_text)
        self.assertEqual(inspector.html_lang, "fr")
        self.assertEqual(inspector.inline_handlers, [])
        self.assertEqual(inspector.inline_styles, [])
        for landmark in ("header", "nav", "main", "h1"):
            self.assertIn(landmark, inspector.tags, f"Balise sémantique <{landmark}> manquante")
        self.assertIn("/static/css/app.css", inspector.stylesheets)
        self.assertIn("/static/js/app.js", inspector.module_scripts)
        self.assertEqual(
            len(inspector.ids),
            len(set(inspector.ids)),
            f"IDs dupliqués dans index.html : {inspector.ids}",
        )
        for required_id in (
            "health-pill",
            "auth-bar",
            "auth-form",
            "token-input",
            "panel-content",
            "toast-region",
            "detail-drawer",
            "confirm-dialog",
        ):
            self.assertIn(required_id, inspector.ids, f"ID requis manquant : {required_id}")

    def test_all_js_relative_imports_resolve_to_existing_modules(self) -> None:
        js_dir = WEB_ROOT / "static" / "js"
        js_files = sorted(js_dir.glob("*.js"))
        self.assertGreaterEqual(len(js_files), 5)
        for js_file in js_files:
            content = js_file.read_text(encoding="utf-8")
            for match in _RELATIVE_IMPORT_RE.finditer(content):
                target = (js_file.parent / match.group(1)).resolve()
                self.assertTrue(
                    target.is_file() and target.is_relative_to(js_dir.resolve()),
                    f"Import relatif cassé dans {js_file.name} : {match.group(1)}",
                )

    def test_api_js_routes_match_registered_backend_routes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            service = CareerApiService(data_dir=Path(tmp) / "data")
            stub = _StubApp()
            dep = build_auth_dependency("T" * 40, http_exception_cls=_StubHTTPException)
            register_routes(
                stub,
                service,
                require_auth=dep,
                depends_fn=lambda fn: fn,
                http_exception_cls=_StubHTTPException,
                html_response_cls=object,
            )

        normalized_backend = {
            (method, _ROUTE_PARAM_RE.sub("{param}", path))
            for method, path in stub.routes
            if path != "/"
        }

        api_js = (WEB_ROOT / "static" / "js" / "api.js").read_text(encoding="utf-8")
        client_routes: set[tuple[str, str]] = set()
        for match in _API_CALL_RE.finditer(api_js):
            raw_path = match.group(1) or match.group(2) or ""
            opts = match.group(3) or ""
            method_match = _METHOD_RE.search(opts)
            method = method_match.group(1) if method_match else "GET"
            normalized_path = _TEMPLATE_PARAM_RE.sub("{param}", raw_path)
            client_routes.add((method, normalized_path))

        self.assertGreaterEqual(len(client_routes), 16)
        for route in sorted(client_routes):
            self.assertIn(
                route,
                normalized_backend,
                f"Route appelée par api.js absente du backend : {route}",
            )

        required_client_routes = {
            ("GET", "/healthz"),
            ("GET", "/api/v1/status"),
            ("GET", "/api/v1/quality/summary"),
            ("GET", "/api/v1/offers"),
            ("GET", "/api/v1/offers/{param}"),
            ("PATCH", "/api/v1/offers/{param}/status"),
            ("GET", "/api/v1/offers/{param}/letter"),
            ("GET", "/api/v1/offers/{param}/letter.pdf"),
            ("GET", "/api/v1/offers/{param}/cv.pdf"),
            ("POST", "/api/v1/offers/{param}/kit"),
            ("GET", "/api/v1/applications"),
            ("POST", "/api/v1/applications/manual"),
            ("DELETE", "/api/v1/applications/manual/{param}"),
            ("GET", "/api/v1/kits"),
            ("GET", "/api/v1/followups"),
            ("GET", "/api/v1/analytics"),
            ("GET", "/api/v1/runs"),
            ("POST", "/api/v1/runs/daily"),
            ("POST", "/api/v1/runs/sync"),
            ("GET", "/api/v1/runs/{param}"),
            ("GET", "/api/v1/interview-prep/{param}"),
            ("GET", "/api/v1/setup"),
            ("PUT", "/api/v1/setup"),
        }
        missing = required_client_routes - client_routes
        self.assertEqual(missing, set(), f"Routes requises non câblées dans api.js : {missing}")

    def test_drawer_focus_restoration_checks_is_connected_and_falls_back_to_panel(self) -> None:
        html_text = (WEB_ROOT / "templates" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="panel-content"', html_text)
        self.assertIn('tabindex="-1"', html_text)

        dom_js_path = WEB_ROOT / "static" / "js" / "dom.js"
        dom_js = dom_js_path.read_text(encoding="utf-8")
        self.assertIn("isConnected", dom_js)
        self.assertIn("panel-content", dom_js)

        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Node.js requis pour vérifier le comportement DOM de dom.js")
        script = f"""
import assert from "node:assert/strict";
const makeEl = (id, attrs = {{}}) => ({{
  id,
  hidden: Boolean(attrs.hidden),
  isConnected: attrs.isConnected ?? true,
  focused: 0,
  classList: {{ add() {{}}, remove() {{}} }},
  addEventListener() {{}},
  replaceChildren() {{}},
  querySelectorAll() {{ return []; }},
  hasAttribute(k) {{ return Object.hasOwn(attrs, k); }},
  focus() {{ this.focused += 1; }},
}});
const backdrop = makeEl("detail-drawer", {{ hidden: true }});
const titleEl = makeEl("drawer-title");
const bodyEl = makeEl("drawer-body");
const closeBtn = makeEl("drawer-close");
const panel = makeEl("panel-content", {{ tabindex: "-1" }});
const activeTab = makeEl("tab-offers");
const rowBtn = makeEl("row-btn", {{ isConnected: true }});
const elements = new Map([
  ["detail-drawer", backdrop],
  ["drawer-title", titleEl],
  ["drawer-body", bodyEl],
  ["drawer-close", closeBtn],
  ["panel-content", panel],
]);
globalThis.document = {{
  activeElement: rowBtn,
  body: {{ classList: {{ add() {{}}, remove() {{}} }} }},
  getElementById: (id) => elements.get(id) ?? null,
  querySelector: (sel) => (sel.includes("aria-selected") ? activeTab : null),
  addEventListener() {{}},
  createTextNode: (t) => ({{ text: t }}),
}};
const {{ createDrawerController }} = await import({dom_js_path.as_uri()!r});
const drawer = createDrawerController();
// Case 1: previousFocus remains connected -> focus restored to rowBtn
drawer.open("Offre 1", {{}});
drawer.close();
assert.equal(rowBtn.focused, 1);
assert.equal(panel.focused, 0);
// Case 2: previousFocus detached after #panel-content re-render -> falls back to #panel-content
globalThis.document.activeElement = rowBtn;
drawer.open("Offre 1", {{}});
rowBtn.isConnected = false;
drawer.close();
assert.equal(rowBtn.focused, 1);
assert.equal(panel.focused, 1);
// Case 3: #panel-content lacks tabindex -> falls back to active tab
panel.hasAttribute = () => false;
rowBtn.isConnected = true;
globalThis.document.activeElement = rowBtn;
drawer.open("Offre 1", {{}});
rowBtn.isConnected = false;
drawer.close();
assert.equal(activeTab.focused, 1);
"""
        proc = subprocess.run(  # noqa: S603
            [str(node_bin), "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Échec test Node dom.js : {proc.stderr}")

    def test_setup_summary_chips_reflect_zones_and_availability(self) -> None:
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, "Node.js requis pour tester views_setup.js")
        setup_js_path = WEB_ROOT / "static" / "js" / "views_setup.js"
        script = f"""
import assert from "node:assert/strict";
const makeNode = (tag) => ({{
  tag,
  className: "",
  textContent: "",
  attrs: {{}},
  children: [],
  setAttribute(k, v) {{ this.attrs[k] = v; }},
  appendChild(child) {{ this.children.push(child); }},
  addEventListener() {{}},
}});
globalThis.document = {{
  createElement: (tag) => makeNode(tag),
  createTextNode: (text) => ({{ text }}),
}};
const {{ buildSetupSummaryChips }} = await import({setup_js_path.as_uri()!r});

const fallbackNode = buildSetupSummaryChips({{
  zones: [{{ name: "Paris" }}, {{ name: "Lyon" }}],
  job_zones: [],
  job_availability: {{
    exclude_sunday: true,
    part_time_only: true,
    max_weekly_hours: 20,
    exclude_long_weekday_shifts: true,
  }},
}});
assert.equal(fallbackNode.attrs.id, "setup-summary-chips");
const fallbackLabels = fallbackNode.children.map((c) => c.textContent);
assert.deepEqual(fallbackLabels, [
  "2 zone(s) Stage",
  "Zones Job : Mêmes que Stage",
  "Dimanche exclu",
  "Temps partiel <= 20h",
  "Journées semaine exclues",
]);

const splitNode = buildSetupSummaryChips({{
  zones: [{{ name: "Paris" }}],
  job_zones: [{{ name: "Bordeaux" }}, {{ name: "Lyon" }}],
  job_availability: {{
    exclude_sunday: false,
    part_time_only: false,
    exclude_long_weekday_shifts: false,
  }},
}});
assert.deepEqual(
  splitNode.children.map((c) => c.textContent),
  ["1 zone(s) Stage", "2 zone(s) Job"],
);
"""
        proc = subprocess.run(  # noqa: S603
            [str(node_bin), "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Échec test Node views_setup.js : {proc.stderr}")

    def _run_node(self, script: str, label: str) -> None:
        node_bin = shutil.which("node")
        self.assertIsNotNone(node_bin, f"Node.js requis pour tester {label}")
        proc = subprocess.run(  # noqa: S603
            [str(node_bin), "--input-type=module", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"Échec test Node {label} :\n{proc.stderr}")

    def test_setup_zones_labels_and_incomplete_validation(self) -> None:
        zones_js_path = WEB_ROOT / "static" / "js" / "setup_zones.js"
        script = f"""
import assert from "node:assert/strict";
const makeNode = (tag) => {{
  let _val = "";
  return {{
    tag, tagName: tag.toUpperCase(), className: "", textContent: "",
    get value() {{ return _val; }},
    set value(v) {{ _val = v == null ? "" : String(v); }},
    attrs: {{}}, children: [],
    setAttribute(k, v) {{ this.attrs[k] = v; if (k === "id") this.id = v; }},
    appendChild(c) {{ this.children.push(c); }},
    replaceChildren(...items) {{ this.children = items; }},
    addEventListener() {{}},
  }};
}};
const walk = (n, out = []) => {{
  if (!n || typeof n !== "object") return out;
  out.push(n);
  for (const c of n.children || []) walk(c, out);
  return out;
}};
globalThis.document = {{ createElement: makeNode, createTextNode: (t) => ({{ text: t }}) }};
const {{ createZoneEditor }} = await import({zones_js_path.as_uri()!r});
const ed = createZoneEditor("Zones", [{{ name: "Lyon", department: "69", lat: 45.75, lon: 4.85, km: 25 }}], 30);
ed.addRow(); // blank row
const nodes = walk(ed.section);
const labels = nodes.filter((n) => n.tag === "label");
const inputs = nodes.filter((n) => n.tag === "input");
assert.equal(labels.length, 10);
for (const lbl of labels) {{
  assert.ok(lbl.attrs.for, `Label missing for: ${{lbl.textContent}}`);
  assert.ok(inputs.some((i) => i.attrs.id === lbl.attrs.for), `Missing input id for ${{lbl.attrs.for}}`);
}}
const ids = inputs.map((i) => i.attrs.id);
assert.equal(new Set(ids).size, ids.length);
const latInputs = inputs.filter((i) => i.attrs.id.startsWith("zone-lat-"));
assert.ok(latInputs.every((i) => i.attrs.step === "any"));
const detailed = ed.readZonesDetailed();
assert.equal(detailed.zones.length, 1);
assert.equal(detailed.incompleteCount, 1);
assert.equal(ed.readZones().length, 1);
"""
        self._run_node(script, "setup_zones.js")

    def test_setup_form_validation_and_help_dialog_backdrop(self) -> None:
        setup_js_path = WEB_ROOT / "static" / "js" / "views_setup.js"
        comp_js_path = WEB_ROOT / "static" / "js" / "components.js"
        script = f"""
import assert from "node:assert/strict";
const toasts = [];
const listeners = {{}};
const makeNode = (tag) => {{
  let _val = "";
  return {{
    tag, tagName: tag.toUpperCase(), className: "", textContent: "", checked: false,
    get value() {{ return _val; }},
    set value(v) {{ _val = v == null ? "" : String(v); }},
    attrs: {{}}, children: [], listeners: {{}},
    setAttribute(k, v) {{ this.attrs[k] = v; if (k === "id") this.id = v; }},
    appendChild(c) {{ this.children.push(c); }},
    replaceChildren(...items) {{ this.children = items; }},
    addEventListener(ev, fn) {{ (this.listeners[ev] ||= []).push(fn); }},
    focus() {{}},
  }};
}};
const toastRegion = makeNode("div");
toastRegion.appendChild = (c) => toasts.push(c);
const helpDialog = {{
  id: "help-dialog", open: false, closed: 0,
  addEventListener(ev, fn) {{ (listeners[ev] ||= []).push(fn); }},
  showModal() {{ this.open = true; }},
  close() {{ this.open = false; this.closed += 1; }},
  getBoundingClientRect() {{ return {{ left: 100, right: 500, top: 100, bottom: 400 }}; }},
}};
const elements = new Map([["toast-region", toastRegion], ["help-dialog", helpDialog], ["help-close", makeNode("button")]]);
globalThis.window = {{ setTimeout: () => 1, clearTimeout() {{}}, localStorage: {{ getItem: () => "", setItem() {{}} }} }};
globalThis.document = {{
  activeElement: null, documentElement: {{ dataset: {{}} }},
  getElementById: (id) => elements.get(id) ?? null,
  createElement: makeNode, createTextNode: (t) => ({{ text: t }}),
}};
globalThis.fetch = async () => ({{
  ok: true,
  json: async () => ({{
    preset: "it_infra_cyber", contracts: ["stage"], zone_preset: "standalone_example",
    job_radius_km: 15, min_score: 70, daily_target: 10, daily_max: 20,
    zones: [{{ name: "Lyon", department: "69", lat: 45.75, lon: 4.85, km: 30 }}],
    job_zones: [], job_availability: {{ max_weekly_hours: 24 }}, facts_count: 1, skills_count: 1, configured: true,
  }}),
}});
const {{ createHelpDialogController }} = await import({comp_js_path.as_uri()!r});
const help = createHelpDialogController();
help.open();
listeners.click.forEach((fn) => fn({{ target: helpDialog, clientX: 105, clientY: 105 }}));
assert.equal(helpDialog.closed, 0);
listeners.click.forEach((fn) => fn({{ target: helpDialog, clientX: 50, clientY: 50 }}));
assert.equal(helpDialog.closed, 1);

const {{ renderSetupView }} = await import({setup_js_path.as_uri()!r});
const container = makeNode("section");
await renderSetupView(container, {{ getToken: () => "tok", isStale: () => false, refreshAll: async () => {{}}, handleError: () => {{}} }});
const form = container.children.find((n) => n.tag === "form");
assert.equal(form.attrs.novalidate, "");
const findById = (n, id) => (n?.attrs?.id === id ? n : (n?.children || []).map((c) => findById(c, id)).find(Boolean));
assert.equal(findById(form, "s-radius").attrs.step, "any");
assert.equal(findById(form, "s-target").attrs.max, "100");
assert.equal(findById(form, "s-max").attrs.max, "200");
findById(form, "s-minscore").value = "";
await form.listeners.submit[0]({{ preventDefault() {{}} }});
assert.ok(toasts.some((t) => t.children?.[0]?.textContent?.includes("Score minimum")));
"""
        self._run_node(script, "views_setup.js + components.js")

    def test_async_drawer_and_offer_shortcuts_and_status_sync(self) -> None:
        detail_js_path = WEB_ROOT / "static" / "js" / "views_offer_detail.js"
        offers_js_path = WEB_ROOT / "static" / "js" / "views_offers.js"
        dom_js_path = WEB_ROOT / "static" / "js" / "dom.js"
        script = f"""
import assert from "node:assert/strict";
const docListeners = {{}};
const makeNode = (tag) => ({{
  tag, tagName: tag.toUpperCase(), className: "", textContent: "", value: "", hidden: false,
  attrs: {{}}, dataset: {{}}, children: [], listeners: {{}},
  classList: {{ add() {{}}, remove() {{}}, toggle() {{}} }},
  setAttribute(k, v) {{ this.attrs[k] = v; if (k === "id") this.id = v; }},
  appendChild(c) {{ this.children.push(c); }},
  replaceChildren(...items) {{ this.children = items; }},
  addEventListener(ev, fn) {{ (this.listeners[ev] ||= []).push(fn); }},
  querySelectorAll() {{ return []; }},
  hasAttribute() {{ return false; }},
  focus() {{}},
  scrollIntoView() {{}},
}});
const elements = new Map([
  ["detail-drawer", makeNode("div")], ["drawer-title", makeNode("h2")],
  ["drawer-body", makeNode("div")], ["drawer-close", makeNode("button")],
  ["toast-region", makeNode("div")], ["panel-content", makeNode("section")],
]);
elements.get("detail-drawer").hidden = true;
globalThis.window = {{ setTimeout: () => 1, clearTimeout() {{}} }};
globalThis.document = {{
  activeElement: null, body: {{ classList: {{ add() {{}}, remove() {{}} }} }},
  getElementById: (id) => elements.get(id) ?? null,
  querySelector: () => null,
  querySelectorAll: () => [{{ dataset: {{ offerId: "o1" }}, classList: {{ toggle() {{}} }}, scrollIntoView() {{}} }}],
  addEventListener(ev, fn) {{ (docListeners[ev] ||= []).push(fn); }},
  createElement: makeNode, createTextNode: (t) => ({{ text: t }}),
}};
const deferred = () => {{ let res; const p = new Promise((r) => {{ res = r; }}); return {{ p, res }}; }};
const d1 = deferred(); const d2 = deferred();
let patchCount = 0;
globalThis.fetch = async (url, opts) => {{
  if (url === "/api/v1/offers/o1") return d1.p;
  if (url === "/api/v1/offers/o2") return d2.p;
  if (url.startsWith("/api/v1/offers?")) return {{ ok: true, json: async () => ({{ total: 1, items: [{{ id: "o1", title: "Dev", status: "new", score: 85, notes: "" }}] }}) }};
  if (url.endsWith("/status") && opts?.method === "PATCH") {{
    patchCount += 1;
    if (patchCount === 1) return {{ ok: true, json: async () => ({{ ok: true }}) }};
    return {{ ok: false, status: 500, statusText: "Err", text: async () => JSON.stringify({{ detail: "fail" }}) }};
  }}
  throw new Error("Unexpected fetch: " + url);
}};
const {{ createDrawerController }} = await import({dom_js_path.as_uri()!r});
const {{ openOfferDetailDrawer }} = await import({detail_js_path.as_uri()!r});
const {{ renderOffersView }} = await import({offers_js_path.as_uri()!r});
const drawer = createDrawerController();
const ctx = {{ state: {{ activeView: "offers", offerFilters: {{}}, zones: [] }}, drawer, getToken: () => "t", isStale: () => false, renderActiveView() {{}}, refreshChrome: async () => true, handleError() {{}} }};
// Escape before resolve must not reopen drawer
const pEscape = openOfferDetailDrawer("o1", ctx);
drawer.close();
d1.res({{ ok: true, json: async () => ({{ id: "o1", title: "Offre 1", status: "new", score: 80, reasons: [], gaps: [] }}) }});
await pEscape;
assert.equal(drawer.isOpen(), false);
// Out-of-order: open o1 (slow) then o2 (fast) -> o1 must not overwrite o2
const d1Slow = deferred();
const origFetch = globalThis.fetch;
globalThis.fetch = async (url, opts) => (url === "/api/v1/offers/o1" ? d1Slow.p : origFetch(url, opts));
const p1 = openOfferDetailDrawer("o1", ctx);
const p2 = openOfferDetailDrawer("o2", ctx);
d2.res({{ ok: true, json: async () => ({{ id: "o2", company: "Beta", title: "Offre 2", status: "new", score: 90, reasons: [], gaps: [] }}) }});
await p2;
d1Slow.res({{ ok: true, json: async () => ({{ id: "o1", company: "Alpha", title: "Offre 1", status: "new", score: 80, reasons: [], gaps: [] }}) }});
await p1;
assert.equal(elements.get("drawer-title").textContent, "Beta — Offre 2");
drawer.close();
globalThis.fetch = origFetch;
// Inline status sync & shortcut guards
const panel = elements.get("panel-content");
await renderOffersView(panel, ctx);
const findSelect = (n) => (n?.tag === "select" && n.attrs["aria-label"]?.startsWith("Statut de") ? n : (n?.children || []).map(findSelect).find(Boolean));
const sel = findSelect(panel);
sel.value = "shortlist";
await sel.listeners.change[0]();
sel.value = "applied";
await sel.listeners.change[0]();
assert.equal(sel.value, "shortlist");
// Shortcut guards: j selects row, Enter on button does not open drawer, isContentEditable ignored
docListeners.keydown.forEach((fn) => fn({{ key: "j", preventDefault() {{}} }}));
globalThis.document.activeElement = {{ tagName: "BUTTON", closest: () => ({{}}) }};
docListeners.keydown.forEach((fn) => fn({{ key: "Enter", preventDefault() {{}} }}));
assert.equal(drawer.isOpen(), false);
globalThis.document.activeElement = {{ tagName: "DIV", isContentEditable: true }};
docListeners.keydown.forEach((fn) => fn({{ key: "o", preventDefault() {{}} }}));
assert.equal(drawer.isOpen(), false);
"""
        self._run_node(script, "views_offer_detail.js + views_offers.js")


if __name__ == "__main__":
    unittest.main()
