"use strict";

const ext = globalThis.browser || globalThis.chrome;
const DEFAULT_BASE_URL = "http://127.0.0.1:8765";

const badgeEl = document.getElementById("ats-badge");
const configBox = document.getElementById("config-box");
const apiUrlInput = document.getElementById("api-url");
const apiTokenInput = document.getElementById("api-token");
const saveBtn = document.getElementById("save-btn");
const cvSlotWrap = document.getElementById("cv-slot-wrap");
const cvSlotSelect = document.getElementById("cv-slot-select");
const letterOptWrap = document.getElementById("letter-opt-wrap");
const attachLetterChk = document.getElementById("attach-letter-chk");
const prepareFillBtn = document.getElementById("prepare-fill-btn");
const profileFillBtn = document.getElementById("profile-fill-btn");
const declareBtn = document.getElementById("declare-btn");
const statusEl = document.getElementById("status-msg");

let currentTabId = null;
let currentTabUrl = "";
let currentOffer = null;
let lastOfferId = "";
let isGenericPage = false;

function setStatus(text, tone = "") {
  statusEl.textContent = text;
  statusEl.className = tone ? `status ${tone}` : "status";
}

async function getActiveTab() {
  const tabs = await ext.tabs.query({ active: true, currentWindow: true });
  return tabs && tabs[0] ? tabs[0] : null;
}

function isHttpWebUrl(rawUrl) {
  try {
    const parsed = new URL(String(rawUrl || ""));
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

async function loadCvSlotSelector(savedCategory) {
  try {
    const res = await ext.runtime.sendMessage({ type: "COPILOT_LIST_CVS" });
    const items = res && res.ok && Array.isArray(res.items) ? res.items : [];
    if (items.length <= 1) {
      cvSlotWrap.hidden = true;
      return;
    }
    cvSlotSelect.textContent = "";
    const autoOpt = document.createElement("option");
    autoOpt.value = "auto";
    autoOpt.textContent = "Automatique (selon l'offre)";
    cvSlotSelect.appendChild(autoOpt);
    for (const item of items) {
      const opt = document.createElement("option");
      opt.value = String(item.category || "");
      opt.textContent = `${item.label || item.category} (${item.filename || "CV.pdf"})`;
      cvSlotSelect.appendChild(opt);
    }
    if (savedCategory && items.some((it) => it.category === savedCategory)) {
      cvSlotSelect.value = savedCategory;
    }
    cvSlotWrap.hidden = false;
  } catch {
    cvSlotWrap.hidden = true;
  }
}

async function ensureContentScriptInjected(tabId) {
  if (!ext.scripting || typeof ext.scripting.executeScript !== "function") {
    throw new Error("Injection à la demande indisponible dans ce navigateur.");
  }
  await ext.scripting.executeScript({
    target: { tabId, allFrames: false },
    files: ["content.js"],
  });
}

async function initPopup() {
  const stored = await ext.storage.local.get([
    "apiBaseUrl",
    "apiToken",
    "lastOfferByUrl",
    "preferredCvCategory",
    "attachValidatedLetter",
  ]);
  apiUrlInput.value = stored.apiBaseUrl || DEFAULT_BASE_URL;
  apiTokenInput.value = stored.apiToken || "";
  attachLetterChk.checked = Boolean(stored.attachValidatedLetter);
  if (!stored.apiToken) {
    configBox.open = true;
  } else {
    void loadCvSlotSelector(stored.preferredCvCategory || "auto");
  }

  const tab = await getActiveTab();
  if (!tab || !tab.id) {
    badgeEl.textContent = "Aucun onglet";
    return;
  }
  currentTabId = tab.id;
  currentTabUrl = String(tab.url || "");
  try {
    const info = await ext.tabs.sendMessage(tab.id, { type: "EXTRACT_OFFER" });
    if (info && info.supported) {
      currentOffer = info;
      isGenericPage = false;
      lastOfferId = (stored.lastOfferByUrl && info.url && stored.lastOfferByUrl[info.url]) || "";
      badgeEl.textContent = `${info.platform} détecté`;
      badgeEl.classList.add("active");
      letterOptWrap.hidden = false;
      prepareFillBtn.hidden = false;
      prepareFillBtn.disabled = false;
      profileFillBtn.className = "btn btn-secondary";
      profileFillBtn.textContent = "Pré-remplir profil + CV seul";
      profileFillBtn.disabled = false;
      declareBtn.hidden = false;
      declareBtn.disabled = false;
      return;
    }
  } catch {
    // Non-ATS page or content script not yet injected
  }

  if (isHttpWebUrl(currentTabUrl)) {
    isGenericPage = true;
    badgeEl.textContent = "À la demande";
    badgeEl.classList.add("active");
    prepareFillBtn.hidden = true;
    letterOptWrap.hidden = true;
    profileFillBtn.className = "btn btn-primary";
    profileFillBtn.textContent = "Pré-remplir cette page (Profil + CV)";
    profileFillBtn.disabled = false;
    declareBtn.hidden = true;
    setStatus("Prêt : clique pour pré-remplir ce formulaire carrière (Taleez, Flatchr, WTTJ, PME…).");
    return;
  }

  badgeEl.textContent = "Page système";
  setStatus("Ouvre une page d'offre ou un formulaire carrière http(s)://.");
}

cvSlotSelect.addEventListener("change", () => {
  void ext.storage.local.set({ preferredCvCategory: cvSlotSelect.value || "auto" });
});

attachLetterChk.addEventListener("change", () => {
  void ext.storage.local.set({ attachValidatedLetter: attachLetterChk.checked });
});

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
        void loadCvSlotSelector(cvSlotSelect.value || "auto");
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
    const cvCategory = cvSlotWrap.hidden ? "auto" : cvSlotSelect.value || "auto";
    const prep = await ext.runtime.sendMessage({
      type: "COPILOT_PREPARE_AND_FETCH",
      offer: currentOffer,
      tabId: currentTabId,
      cvCategory,
      attachValidatedLetter: attachLetterChk.checked,
    });
    if (!prep || !prep.ok) {
      throw new Error((prep && prep.error) || "Échec côté Career Copilot.");
    }
    lastOfferId = prep.offerId || "";
    const fillRes =
      prep.fillRes ||
      (await ext.tabs.sendMessage(currentTabId, {
        type: "FILL_FORM",
        payload: prep,
      }));
    const fieldsCount =
      (fillRes && typeof fillRes.filledCount === "number"
        ? fillRes.filledCount
        : fillRes && fillRes.filledFields && fillRes.filledFields.length) || 0;
    const attachedCv = Boolean(fillRes && fillRes.attachedCv);
    const attachedLetter = Boolean(fillRes && fillRes.attachedLetter);
    const scanned = (fillRes && fillRes.scannedInputs) || 0;
    if (fillRes && fillRes.profileConfigured === false) {
      setStatus(
        "Profil non configuré sur ce serveur. Vérifie l'URL locale (8765) ou enregistre ton profil.",
        "err",
      );
    } else if (fieldsCount === 0 && !attachedCv && !attachedLetter) {
      setStatus(
        `0 champ pré-rempli (${scanned} détecté(s)). Recharge l'onglet après mise à jour de l'extension.`,
        "err",
      );
    } else {
      const extras = [];
      if (attachedCv) extras.push("CV PDF joint");
      else if (prep.cvReady === false) extras.push("ajoute ton CV dans Mon profil");
      if (attachedLetter) extras.push("Lettre PDF jointe");
      else if (attachLetterChk.checked && !prep.letterValidated) {
        extras.push("lettre non jointe (brouillon non validé)");
      }
      const suffix = extras.length ? ` (${extras.join(" · ")})` : "";
      setStatus(`${fieldsCount} champ(s) pré-rempli(s)${suffix}. Relis et clique Envoyer.`, "ok");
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
  setStatus("Pré-remplissage du profil et du CV PDF…");
  try {
    if (isGenericPage) {
      await ensureContentScriptInjected(currentTabId);
    }
    const cvCategory = cvSlotWrap.hidden ? "auto" : cvSlotSelect.value || "auto";
    const res = await ext.runtime.sendMessage({
      type: "COPILOT_PROFILE_ONLY",
      includeCv: true,
      cvCategory,
    });
    if (!res || !res.ok) {
      throw new Error((res && res.error) || "Impossible de lire le profil.");
    }
    const fillPayload = {
      profile: res.profile,
      cvPdfBase64: res.cvPdfBase64 || "",
      cvFilename: res.cvFilename || "",
    };
    const fillRes = isGenericPage
      ? await ext.tabs.sendMessage(currentTabId, { type: "FILL_FORM", payload: fillPayload }, { frameId: 0 })
      : await ext.tabs.sendMessage(currentTabId, { type: "FILL_FORM", payload: fillPayload });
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
        `0 champ pré-rempli (${scanned} détecté(s)) sur cette page. Ouvre d'abord le formulaire.`,
        "err",
      );
    } else {
      const cvMsg = attachedCv ? " + CV PDF joint" : "";
      setStatus(`${fieldsCount} champ(s) pré-rempli(s)${cvMsg}. Vérifie avant envoi.`, "ok");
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
