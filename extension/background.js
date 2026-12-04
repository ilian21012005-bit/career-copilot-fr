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
    throw new Error("Configure d'abord ta clé d'accès locale dans l'extension.");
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
    throw new Error(data.detail || `Le serveur local a renvoyé une erreur (code ${res.status})`);
  }
  return data;
}

function sanitizePdfFilename(raw, fallback) {
  const base = String(raw || "")
    .replace(/^.*[/\\]/, "")
    .replace(/[^A-Za-z0-9._-]+/g, "-")
    .replace(/^[.-]+|[.-]+$/g, "")
    .slice(0, 90);
  if (!base) return fallback;
  return base.toLowerCase().endsWith(".pdf") ? base : `${base}.pdf`;
}

function filenameFromDisposition(header, fallback) {
  if (header) {
    const m = String(header).match(/filename\*?=(?:UTF-8''|"?)([^";\r\n]+)/i);
    if (m && m[1]) {
      try {
        return sanitizePdfFilename(decodeURIComponent(m[1]), fallback);
      } catch {
        return sanitizePdfFilename(m[1], fallback);
      }
    }
  }
  return fallback;
}

async function apiPdfWithFilename(path, fallbackFilename) {
  const { baseUrl, token } = await getConfig();
  if (!token) return { base64: "", filename: fallbackFilename };
  const res = await fetch(`${baseUrl}${path}`, {
    headers: { Authorization: `Bearer ${token}` },
    signal: AbortSignal.timeout(30000),
  });
  if (!res.ok) return { base64: "", filename: fallbackFilename };
  const buf = await res.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return {
    base64: btoa(binary),
    filename: filenameFromDisposition(res.headers.get("Content-Disposition"), fallbackFilename),
  };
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
      version: status.version || "6.0.0",
      workspace: status.workspace_label || "local",
      candidate: status.candidate_name || "",
      profileConfigured: Boolean(status.profile_configured),
    };
  }

  if (msg.type === "COPILOT_LIST_CVS") {
    const data = await apiJson("/api/v1/cvs");
    const uploaded = Array.isArray(data.items)
      ? data.items.filter((it) => it && it.uploaded)
      : [];
    return { ok: true, items: uploaded };
  }

  if (msg.type === "COPILOT_QUICK_COPY_DATA") {
    const profile = await apiJson("/api/v1/copilot/profile");
    if (!profile || !profile.configured) {
      return { ok: false, configured: false };
    }
    let letter = "";
    const oid = String(msg.offerId || "").trim();
    if (oid) {
      const lRes = await apiJson(`/api/v1/offers/${encodeURIComponent(oid)}/letter`).catch(
        () => null,
      );
      if (lRes && lRes.letter) letter = String(lRes.letter);
    }
    return { ok: true, configured: true, profile, letter };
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
    let cvPdfBase64 = "";
    let cvFilename = "";
    if (msg.includeCv) {
      const validIdRe = /^[a-z0-9][a-z0-9_-]{1,47}$/i;
      const reqCvId = String(msg.cvId || "").trim();
      let chosenCat = String(msg.cvCategory || "").trim();
      let pdfEndpoint = "";
      if (reqCvId && reqCvId !== "auto") {
        if (["stage", "alternance", "job"].includes(reqCvId)) {
          chosenCat = reqCvId;
        } else if (validIdRe.test(reqCvId)) {
          pdfEndpoint = `/api/v1/cvs/item/${encodeURIComponent(reqCvId)}.pdf`;
        }
      }
      if (!pdfEndpoint && (!chosenCat || chosenCat === "auto")) {
        const cvs = await apiJson("/api/v1/cvs").catch(() => ({ items: [] }));
        const uploaded = Array.isArray(cvs.items) ? cvs.items.filter((it) => it && it.uploaded) : [];
        const hint = `${String(msg.tabTitle || "")} ${String(msg.tabUrl || "")}`.toLowerCase();
        let inferred = "";
        if (/(alternan|apprenti|contrat\s+pro)/i.test(hint)) inferred = "alternance";
        else if (/(job\s+[eé]tudiant|temps\s+partiel|week-?end|caissier|vendeur)/i.test(hint)) {
          inferred = "job";
        } else if (/(stage|intern)/i.test(hint)) {
          inferred = "stage";
        }
        const chosen =
          (inferred &&
            (uploaded.find((it) => it.category === inferred && it.is_default) ||
              uploaded.find((it) => it.category === inferred))) ||
          uploaded.find((it) => it.is_default) ||
          uploaded[0] ||
          null;
        if (chosen) {
          const cid = String(chosen.id || "").trim();
          const ccat = String(chosen.category || "").trim();
          if (cid && validIdRe.test(cid)) {
            pdfEndpoint = `/api/v1/cvs/item/${encodeURIComponent(cid)}.pdf`;
          } else if (["stage", "alternance", "job"].includes(ccat)) {
            pdfEndpoint = `/api/v1/cvs/${encodeURIComponent(ccat)}.pdf`;
          }
        }
      } else if (!pdfEndpoint && ["stage", "alternance", "job"].includes(chosenCat)) {
        pdfEndpoint = `/api/v1/cvs/${encodeURIComponent(chosenCat)}.pdf`;
      }
      if (pdfEndpoint) {
        const safeName = (profile.full_name || "Candidat").replace(/[^A-Za-z0-9_-]+/g, "-");
        const pdf = await apiPdfWithFilename(
          pdfEndpoint,
          `CV-${safeName}.pdf`,
        ).catch(() => ({ base64: "", filename: "" }));
        cvPdfBase64 = pdf.base64;
        cvFilename = pdf.filename;
      }
    }
    return { ok: true, profile, cvPdfBase64, cvFilename, cvReady: Boolean(cvPdfBase64) };
  }

  if (msg.type === "COPILOT_PREPARE_AND_FETCH") {
    const offer = msg.offer || {};
    const validIdRe = /^[a-z0-9][a-z0-9_-]{1,47}$/i;
    const rawCvId = String(msg.cvId || "").trim();
    const explicitCvId =
      rawCvId &&
      rawCvId !== "auto" &&
      !["stage", "alternance", "job"].includes(rawCvId) &&
      validIdRe.test(rawCvId)
        ? rawCvId
        : "";
    const cvCategory = ["stage", "alternance", "job"].includes(rawCvId)
      ? rawCvId
      : String(msg.cvCategory || "").trim();
    const attachValidatedLetter = Boolean(msg.attachValidatedLetter);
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
    const safeName = (profile.full_name || "Candidat").replace(/[^A-Za-z0-9_-]+/g, "-");
    let letter = "";
    let letterValidated = false;
    let cvPdfBase64 = "";
    let cvFilename = `CV-${safeName}.pdf`;
    let letterPdfBase64 = "";
    let letterFilename = "";

    if (offerId) {
      // Reuse existing prepared letter without overwriting or triggering slow LLM calls
      let letterRes = await apiJson(
        `/api/v1/offers/${encodeURIComponent(offerId)}/letter`,
      ).catch(() => null);
      if (!letterRes) {
        const kitCvQs = explicitCvId ? `&cv_id=${encodeURIComponent(explicitCvId)}` : "";
        await apiJson(`/api/v1/offers/${encodeURIComponent(offerId)}/kit?allow_ai=false${kitCvQs}`, {
          method: "POST",
        });
        letterRes = await apiJson(
          `/api/v1/offers/${encodeURIComponent(offerId)}/letter`,
        ).catch(() => ({ letter: "", is_customized: false }));
      }
      letter = String((letterRes && letterRes.letter) || "");
      letterValidated = Boolean(letterRes && letterRes.is_customized);

      const cvQs = explicitCvId
        ? `?cv_id=${encodeURIComponent(explicitCvId)}`
        : cvCategory && ["stage", "alternance", "job"].includes(cvCategory)
          ? `?category=${encodeURIComponent(cvCategory)}`
          : "";
      const cvRes = await apiPdfWithFilename(
        `/api/v1/offers/${encodeURIComponent(offerId)}/cv.pdf${cvQs}`,
        cvFilename,
      ).catch(() => ({ base64: "", filename: cvFilename }));
      cvPdfBase64 = cvRes.base64;
      cvFilename = cvRes.filename;

      // Safety rule: NEVER auto-attach an unreviewed generic template cover letter PDF
      if (attachValidatedLetter && letterValidated) {
        const ldmRes = await apiPdfWithFilename(
          `/api/v1/offers/${encodeURIComponent(offerId)}/letter.pdf`,
          `Lettre-${safeName}.pdf`,
        ).catch(() => ({ base64: "", filename: "" }));
        letterPdfBase64 = ldmRes.base64;
        letterFilename = ldmRes.filename;
      }
    }

    const payload = {
      profile,
      letter,
      cvPdfBase64,
      cvFilename,
      letterPdfBase64,
      letterFilename,
    };
    if (typeof msg.tabId === "number") {
      const targetFrameId = Number.isInteger(msg.frameId) && msg.frameId >= 0 ? msg.frameId : 0;
      const fillRes = await ext.tabs.sendMessage(
        msg.tabId,
        { type: "FILL_FORM", payload },
        { frameId: targetFrameId },
      );
      return {
        ok: true,
        offerId,
        cvReady: Boolean(cvPdfBase64),
        letterValidated,
        letterReady: Boolean(letterPdfBase64),
        fillRes,
      };
    }
    return {
      ok: true,
      offerId,
      cvReady: Boolean(cvPdfBase64),
      letterValidated,
      letterReady: Boolean(letterPdfBase64),
      ...payload,
    };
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
    const channel = msg.platform ? `copilot-${msg.platform}` : "copilot-ats";
    const note = "Candidature préparée via extension Co-pilot (validation humaine)";
    try {
      await apiJson("/api/v1/applications/manual", {
        method: "POST",
        body: {
          offer_id: offerId || undefined,
          url: rawUrl ? rawUrl.slice(0, 2000) : undefined,
          channel,
          note,
        },
      });
    } catch (firstErr) {
      const msgTxt = firstErr instanceof Error ? firstErr.message.toLowerCase() : "";
      if (!rawUrl || (!msgTxt.includes("introuvable") && !msgTxt.includes("404"))) {
        throw firstErr;
      }
      const imported = await apiJson("/api/v1/offers/import", {
        method: "POST",
        body: {
          url: rawUrl.slice(0, 2000),
          title: String(msg.title || "").trim().slice(0, 200) || undefined,
          company: String(msg.company || "").trim().slice(0, 120) || undefined,
          fetch_remote: false,
        },
      });
      const newId = imported && imported.offer && imported.offer.id ? String(imported.offer.id) : "";
      await apiJson("/api/v1/applications/manual", {
        method: "POST",
        body: {
          offer_id: newId || undefined,
          url: rawUrl.slice(0, 2000),
          channel,
          note,
        },
      });
    }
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
