"use strict";

const ext = globalThis.browser || globalThis.chrome;
const DEFAULT_BASE_URL = "http://127.0.0.1:8765";

function isLoopbackOrigin(rawUrl) {
  try {
    const parsed = new URL(String(rawUrl || "").trim());
    const host = (parsed.hostname || "").toLowerCase();
    return (
      parsed.protocol === "http:" &&
      (host === "127.0.0.1" || host === "localhost" || host === "::1" || host === "[::1]") &&
      parsed.pathname === "/" &&
      !parsed.search &&
      !parsed.hash &&
      !parsed.username &&
      !parsed.password
    );
  } catch {
    return false;
  }
}

async function getConfig() {
  const stored = await ext.storage.local.get(["apiBaseUrl", "apiToken"]);
  const baseUrl = String(stored.apiBaseUrl || DEFAULT_BASE_URL).trim().replace(/\/+$/, "");
  const token = String(stored.apiToken || "").trim();
  if (!isLoopbackOrigin(baseUrl)) {
    throw new Error("URL locale refusée : seuls http://127.0.0.1:<port> et http://localhost:<port> sont autorisés.");
  }
  return { baseUrl, token };
}

async function apiJson(path, options = {}) {
  const { baseUrl, token } = await getConfig();
  if (!token) {
    throw new Error("Jeton Bearer local manquant dans la configuration.");
  }
  const headers = {
    Accept: "application/json",
    Authorization: `Bearer ${token}`,
  };
  if (options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(`${baseUrl}${path}`, {
    method: options.method || "GET",
    headers,
    body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
    signal: AbortSignal.timeout(30000),
  });
  const text = await res.text();
  let data = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    throw new Error(data.detail || `Erreur API HTTP ${res.status}`);
  }
  return data;
}

async function apiBytesBase64(path) {
  const { baseUrl, token } = await getConfig();
  if (!token) return "";
  const res = await fetch(`${baseUrl}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal: AbortSignal.timeout(30000),
  });
  if (!res.ok) return "";
  const buf = await res.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function detectContractHint(offer) {
  const blob = `${offer.title || ""} ${offer.text || ""}`.toLowerCase();
  if (/(alternance|apprentissage|contrat pro)/.test(blob)) {
    return "alternance";
  }
  if (/(job [eé]tudiant|temps partiel|vendeur|caissier|[eé]quipier)/.test(blob)) {
    return "job";
  }
  return "stage";
}

async function handleMessage(msg) {
  if (!msg || !msg.type) return { ok: false, error: "Message invalide" };

  if (msg.type === "TEST_CONNECTION") {
    const status = await apiJson("/api/v1/status");
    return {
      ok: true,
      version: status.version || "5.4.0",
      workspace: status.workspace_label || "local",
      candidate: status.candidate_name || "",
      profileConfigured: Boolean(status.profile_configured),
    };
  }

  if (msg.type === "COPILOT_PROFILE_ONLY") {
    const profile = await apiJson("/api/v1/copilot/profile");
    if (!profile || !profile.configured) {
      return {
        ok: false,
        error:
          "Profil non configuré sur ce serveur local. Vérifie l'URL locale (ex: http://127.0.0.1:8765) ou enregistre ton profil.",
      };
    }
    return { ok: true, profile };
  }

  if (msg.type === "COPILOT_PREPARE_AND_FETCH") {
    const offer = msg.offer || {};
    const profile = await apiJson("/api/v1/copilot/profile");
    if (!profile || !profile.configured) {
      return {
        ok: false,
        error:
          "Profil non configuré sur ce serveur local. Vérifie l'URL locale (ex: http://127.0.0.1:8765) ou enregistre ton profil.",
      };
    }
    const imported = await apiJson("/api/v1/offers/import", {
      method: "POST",
      body: {
        url: String(offer.url || "").slice(0, 2000),
        title: String(offer.title || "Candidature ATS").slice(0, 190),
        company: String(offer.company || "").slice(0, 130),
        contract: detectContractHint(offer),
        text: String(offer.text || "").slice(0, 18000),
        fetch_remote: false,
      },
    });
    const offerId = String((imported.offer && imported.offer.id) || "");
    if (offerId && offer.url) {
      const store = await ext.storage.local.get(["lastOfferByUrl"]);
      const byUrl = { ...(store.lastOfferByUrl || {}) };
      byUrl[String(offer.url)] = offerId;
      const keys = Object.keys(byUrl);
      if (keys.length > 50) delete byUrl[keys[0]];
      await ext.storage.local.set({ lastOfferByUrl: byUrl });
    }
    let letter = "";
    let cvPdfBase64 = "";
    if (offerId) {
      await apiJson(`/api/v1/offers/${encodeURIComponent(offerId)}/kit`, {
        method: "POST",
      });
      const [letterRes, cvB64] = await Promise.all([
        apiJson(`/api/v1/offers/${encodeURIComponent(offerId)}/letter`).catch(() => ({ letter: "" })),
        apiBytesBase64(`/api/v1/offers/${encodeURIComponent(offerId)}/cv.pdf`).catch(() => ""),
      ]);
      letter = String(letterRes.letter || "");
      cvPdfBase64 = cvB64;
    }
    const safeName = (profile.full_name || "Candidat").replace(/[^A-Za-z0-9_-]+/g, "-");
    const payload = {
      profile,
      letter,
      cvPdfBase64,
      cvFilename: `CV-${safeName}.pdf`,
    };
    if (typeof msg.tabId === "number") {
      const fillRes = await ext.tabs.sendMessage(msg.tabId, {
        type: "FILL_FORM",
        payload,
      });
      return { ok: true, offerId, cvReady: Boolean(cvPdfBase64), fillRes };
    }
    return { ok: true, offerId, cvReady: Boolean(cvPdfBase64), ...payload };
  }

  if (msg.type === "COPILOT_DECLARE_APPLIED") {
    let offerId = msg.offerId || "";
    const rawUrl = String(msg.url || "").trim();
    const normUrl = rawUrl.replace(/\/apply\/?(\?.*)?$/, "");
    if (!offerId && rawUrl) {
      const store = await ext.storage.local.get(["lastOfferByUrl"]);
      const byUrl = store.lastOfferByUrl || {};
      offerId = byUrl[rawUrl] || byUrl[normUrl] || "";
    }
    await apiJson("/api/v1/applications/manual", {
      method: "POST",
      body: {
        offer_id: offerId || undefined,
        url: rawUrl ? rawUrl.slice(0, 500) : undefined,
        channel: msg.platform ? `copilot-${msg.platform}` : "copilot-ats",
        note: "Candidature préparée via extension Co-pilot (validation humaine)",
      },
    });
    return { ok: true };
  }

  return { ok: false, error: "Action inconnue" };
}

ext.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!sender || sender.id !== ext.runtime.id || sender.tab) return false;
  handleMessage(msg)
    .then((res) => sendResponse(res))
    .catch((err) => sendResponse({ ok: false, error: err instanceof Error ? err.message : String(err) }));
  return true;
});
