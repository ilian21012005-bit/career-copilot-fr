/** Safe DOM helpers (textContent + addEventListener), status labels, toasts, drawer focus trap. */

export const STATUS_META = {
  new: ["Nouvelle", "accent"],
  shortlist: ["Shortlist", "accent"],
  prepared: ["Kit prêt", "warning"],
  to_finish: ["À finaliser", "warning"],
  applied: ["Envoyée", "success"],
  sent: ["Envoyée", "success"],
  replied: ["Réponse", "success"],
  interview: ["Entretien", "success"],
  submission_pending: ["Envoi en cours", "warning"],
  submission_unknown: ["À vérifier", "danger"],
  ignored: ["Ignorée", "neutral"],
  running: ["En cours", "accent"],
  success: ["Succès", "success"],
  succeeded: ["Succès", "success"],
  failed: ["Échec", "danger"],
  timed_out: ["Expiré", "danger"],
  fresh: ["À jour", "success"],
  stale: ["Obsolète", "warning"],
  unknown: ["Inconnu", "neutral"],
  info: ["Info", "neutral"],
  warning: ["Attention", "warning"],
  critical: ["Critique", "danger"],
  ok: ["OK", "success"],
  degraded: ["Dégradé", "warning"],
  error: ["Erreur", "danger"],
};

export const statusLabel = (value) => (STATUS_META[String(value || "").toLowerCase()] || [String(value || "—")])[0];

export function safeHttpUrl(raw) {
  if (!raw || typeof raw !== "string") return null;
  try {
    const parsed = new URL(raw.trim(), window.location.origin);
    return parsed.protocol === "http:" || parsed.protocol === "https:" ? parsed.href : null;
  } catch {
    return null;
  }
}

export function el(tag, attrs = null, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [key, val] of Object.entries(attrs)) {
      if (val === null || val === undefined || val === false) continue;
      if (key === "className") node.className = String(val);
      else if (key === "text") node.textContent = String(val);
      else if (key === "dataset" && typeof val === "object") {
        for (const [dk, dv] of Object.entries(val)) {
          if (dv !== undefined && dv !== null) node.dataset[dk] = String(dv);
        }
      } else if (key === "on" && typeof val === "object") {
        for (const [ev, handler] of Object.entries(val)) {
          if (typeof handler === "function") node.addEventListener(ev, handler);
        }
      } else if (key === "value" || key === "checked" || key === "disabled" || key === "selected") {
        node[key] = val;
      } else if (val === true) node.setAttribute(key, "");
      else node.setAttribute(key, String(val));
    }
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.appendChild(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

export function externalLink(rawUrl, label, className = "cell-link") {
  const safe = safeHttpUrl(rawUrl);
  if (!safe) return null;
  return el("a", { href: safe, target: "_blank", rel: "noopener noreferrer", className, text: label });
}

export const badge = (text, tone = "neutral") => el("span", { className: `badge badge-${tone}`, text });

export function statusBadge(value) {
  const key = String(value || "unknown").toLowerCase();
  const [label, tone] = STATUS_META[key] || [String(value || "—"), "neutral"];
  return badge(label, tone);
}

export function formatDate(iso) {
  if (!iso) return "—";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) return String(iso).slice(0, 16);
  return parsed.toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function stateBox(kind, message, actionNode = null) {
  return el("div", { className: kind === "error" ? "state-box is-error" : "state-box" }, el("p", { text: message }), ...(actionNode ? [actionNode] : []));
}

export function showToast(message, tone = "success") {
  const region = document.getElementById("toast-region");
  if (!region) return;
  const closeBtn = el("button", { type: "button", className: "toast-close", "aria-label": "Fermer la notification", text: "×" });
  const item = el("div", { className: `toast toast-${tone}` }, el("span", { text: message }), closeBtn);
  const timer = window.setTimeout(() => item.remove(), 4500);
  closeBtn.addEventListener("click", () => {
    window.clearTimeout(timer);
    item.remove();
  });
  region.appendChild(item);
}

const FOCUSABLE_SEL = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function createDrawerController() {
  const backdrop = document.getElementById("detail-drawer");
  const titleEl = document.getElementById("drawer-title");
  const bodyEl = document.getElementById("drawer-body");
  const closeBtn = document.getElementById("drawer-close");
  let previousFocus = null, openSeq = 0;

  const close = () => {
    if (!backdrop || backdrop.hidden) return;
    openSeq += 1;
    backdrop.hidden = true;
    document.body.classList.remove("has-drawer-open");
    if (bodyEl) bodyEl.replaceChildren();
    const panel = document.getElementById("panel-content");
    const fallback = (panel && panel.hasAttribute("tabindex") ? panel : null) || document.querySelector('[role="tab"][aria-selected="true"]');
    const target = previousFocus && previousFocus.isConnected && typeof previousFocus.focus === "function" ? previousFocus : fallback;
    if (target && typeof target.focus === "function") target.focus();
    previousFocus = null;
  };
  const open = (title, contentNode) => {
    if (!backdrop || !titleEl || !bodyEl) return 0;
    openSeq += 1;
    if (backdrop.hidden) previousFocus = document.activeElement;
    titleEl.textContent = title;
    if (contentNode) bodyEl.replaceChildren(contentNode);
    else bodyEl.replaceChildren();
    backdrop.hidden = false;
    document.body.classList.add("has-drawer-open");
    closeBtn?.focus();
    return openSeq;
  };

  closeBtn?.addEventListener("click", close);
  backdrop?.addEventListener("click", (ev) => {
    if (ev.target === backdrop) close();
  });
  document.addEventListener("keydown", (ev) => {
    if (!backdrop || backdrop.hidden) return;
    if (ev.key === "Escape") { ev.preventDefault(); close(); return; }
    if (ev.key !== "Tab") return;
    const focusables = [...backdrop.querySelectorAll(FOCUSABLE_SEL)].filter((n) => n.offsetParent !== null);
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (ev.shiftKey && document.activeElement === first) { ev.preventDefault(); last.focus(); }
    else if (!ev.shiftKey && document.activeElement === last) { ev.preventDefault(); first.focus(); }
  });
  return { open, close, isOpen: () => Boolean(backdrop && !backdrop.hidden), getSeq: () => openSeq };
}
