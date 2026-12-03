"use strict";

const ext = globalThis.browser || globalThis.chrome;
const DEFAULT_BASE_URL = "http://127.0.0.1:8765";

const badgeEl = document.getElementById("ats-badge");
const configBox = document.getElementById("config-box");
const apiUrlInput = document.getElementById("api-url");
const apiTokenInput = document.getElementById("api-token");
const saveBtn = document.getElementById("save-btn");
const prepareFillBtn = document.getElementById("prepare-fill-btn");
const profileFillBtn = document.getElementById("profile-fill-btn");
const declareBtn = document.getElementById("declare-btn");
const statusEl = document.getElementById("status-msg");

let currentTabId = null;
let currentOffer = null;
let lastOfferId = "";

function setStatus(text, tone = "") {
  statusEl.textContent = text;
  statusEl.className = tone ? `status ${tone}` : "status";
}

async function getActiveTab() {
  const tabs = await ext.tabs.query({ active: true, currentWindow: true });
  return tabs && tabs[0] ? tabs[0] : null;
}

async function initPopup() {
  const stored = await ext.storage.local.get(["apiBaseUrl", "apiToken", "lastOfferByUrl"]);
  apiUrlInput.value = stored.apiBaseUrl || DEFAULT_BASE_URL;
  apiTokenInput.value = stored.apiToken || "";
  if (!stored.apiToken) {
    configBox.open = true;
  }

  const tab = await getActiveTab();
  if (!tab || !tab.id) {
    badgeEl.textContent = "Aucun onglet";
    return;
  }
  currentTabId = tab.id;
  try {
    const info = await ext.tabs.sendMessage(tab.id, { type: "EXTRACT_OFFER" });
    if (info && info.supported) {
      currentOffer = info;
      lastOfferId = (stored.lastOfferByUrl && info.url && stored.lastOfferByUrl[info.url]) || "";
      badgeEl.textContent = `${info.platform} détecté`;
      badgeEl.classList.add("active");
      prepareFillBtn.disabled = false;
      profileFillBtn.disabled = false;
      declareBtn.disabled = false;
      return;
    }
  } catch {
    // Non-ATS page or content script not injected
  }
  badgeEl.textContent = "Page hors ATS";
  setStatus("Ouvre une page SmartRecruiters, Greenhouse, Lever, Ashby, Teamtailor ou Recruitee.");
}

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

saveBtn.addEventListener("click", async () => {
  const apiBaseUrl = (apiUrlInput.value || DEFAULT_BASE_URL).trim().replace(/\/+$/, "");
  const apiToken = (apiTokenInput.value || "").trim();
  if (!isLoopbackOrigin(apiBaseUrl)) {
    setStatus("URL locale refusée : utilise http://127.0.0.1:<port> ou http://localhost:<port>.", "err");
    return;
  }
  try {
    await ext.storage.local.set({ apiBaseUrl, apiToken });
    setStatus("Test de connexion…");
    const res = await ext.runtime.sendMessage({ type: "TEST_CONNECTION" });
    if (res && res.ok) {
      if (res.profileConfigured === false) {
        setStatus(
          `Connecté (${res.workspace} · v${res.version}) mais profil non configuré sur ce port.`,
          "err",
        );
      } else {
        setStatus(`Connecté (${res.workspace} · v${res.version})`, "ok");
        configBox.open = false;
      }
    } else {
      setStatus((res && res.error) || "Échec de connexion.", "err");
    }
  } catch (err) {
    setStatus(err instanceof Error ? err.message : "Échec de connexion.", "err");
  }
});

prepareFillBtn.addEventListener("click", async () => {
  if (!currentTabId || !currentOffer) return;
  prepareFillBtn.disabled = true;
  setStatus("Import de l'offre + récupération de ton CV PDF…");
  try {
    const prep = await ext.runtime.sendMessage({
      type: "COPILOT_PREPARE_AND_FETCH",
      offer: currentOffer,
      tabId: currentTabId,
    });
    if (!prep || !prep.ok) {
      throw new Error((prep && prep.error) || "Échec côté Career Copilot.");
    }
    lastOfferId = prep.offerId || "";
    const fillRes = prep.fillRes || await ext.tabs.sendMessage(currentTabId, {
      type: "FILL_FORM",
      payload: prep,
    });
    const fieldsCount =
      (fillRes && typeof fillRes.filledCount === "number"
        ? fillRes.filledCount
        : fillRes && fillRes.filledFields && fillRes.filledFields.length) || 0;
    const attachedCv = Boolean(fillRes && fillRes.attachedCv);
    const scanned = (fillRes && fillRes.scannedInputs) || 0;
    if (fillRes && fillRes.profileConfigured === false) {
      setStatus(
        "Profil non configuré sur ce serveur. Vérifie l'URL locale (8765) ou enregistre ton profil.",
        "err",
      );
    } else if (fieldsCount === 0 && !attachedCv) {
      setStatus(
        `0 champ pré-rempli (${scanned} détecté(s)). Recharge l'onglet après mise à jour de l'extension.`,
        "err",
      );
    } else {
      const cvMsg = attachedCv
        ? " + ton CV PDF joint"
        : prep.cvReady === false
          ? " (ajoute ton CV PDF dans Profil → Mes CV)"
          : "";
      setStatus(
        `${fieldsCount} champ(s) pré-rempli(s)${cvMsg}. Relis et clique Envoyer.`,
        "ok",
      );
    }
  } catch (err) {
    setStatus(err instanceof Error ? err.message : "Erreur Co-pilot.", "err");
  } finally {
    prepareFillBtn.disabled = false;
  }
});

profileFillBtn.addEventListener("click", async () => {
  if (!currentTabId) return;
  profileFillBtn.disabled = true;
  setStatus("Pré-remplissage du profil…");
  try {
    const res = await ext.runtime.sendMessage({ type: "COPILOT_PROFILE_ONLY" });
    if (!res || !res.ok) {
      throw new Error((res && res.error) || "Impossible de lire le profil.");
    }
    const fillRes = await ext.tabs.sendMessage(currentTabId, {
      type: "FILL_FORM",
      payload: { profile: res.profile },
    });
    const fieldsCount =
      (fillRes && typeof fillRes.filledCount === "number"
        ? fillRes.filledCount
        : fillRes && fillRes.filledFields && fillRes.filledFields.length) || 0;
    const scanned = (fillRes && fillRes.scannedInputs) || 0;
    if (fillRes && fillRes.profileConfigured === false) {
      setStatus(
        "Profil non configuré sur ce serveur. Vérifie l'URL locale (8765) ou enregistre ton profil.",
        "err",
      );
    } else if (fieldsCount === 0) {
      setStatus(
        `0 champ pré-rempli (${scanned} détecté(s)). Recharge l'onglet après mise à jour de l'extension.`,
        "err",
      );
    } else {
      setStatus(`${fieldsCount} champ(s) pré-rempli(s). Vérifie avant envoi.`, "ok");
    }
  } catch (err) {
    setStatus(err instanceof Error ? err.message : "Erreur de pré-remplissage.", "err");
  } finally {
    profileFillBtn.disabled = false;
  }
});

declareBtn.addEventListener("click", async () => {
  if (!currentOffer) return;
  declareBtn.disabled = true;
  setStatus("Enregistrement dans Suivi & Relances…");
  try {
    const res = await ext.runtime.sendMessage({
      type: "COPILOT_DECLARE_APPLIED",
      offerId: lastOfferId,
      url: currentOffer.url,
      platform: currentOffer.platform,
    });
    if (!res || !res.ok) {
      throw new Error((res && res.error) || "Enregistrement refusé.");
    }
    setStatus("Candidature enregistrée (relance J+7 active).", "ok");
  } catch (err) {
    setStatus(err instanceof Error ? err.message : "Erreur d'enregistrement.", "err");
  } finally {
    declareBtn.disabled = false;
  }
});

void initPopup();
