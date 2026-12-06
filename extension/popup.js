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
const iframeBox = document.getElementById("iframe-box");
const openIframeBtn = document.getElementById("open-iframe-btn");
const missingBtn = document.getElementById("missing-btn");
const quickCopyBox = document.getElementById("quick-copy-box");
const quickCopyGrid = document.getElementById("quick-copy-grid");
const statusEl = document.getElementById("status-msg");

let currentTabId = null;
let currentTabUrl = "";
let currentTabTitle = "";
let targetFrameId = 0;
let currentOffer = null;
let lastOfferId = "";
let isGenericPage = false;
let detectedIframeUrl = "";

function setStatus(text, tone = "") {
  statusEl.textContent = text;
  statusEl.className = tone ? `status ${tone}` : "status";
}

function showIframeBanner(url) {
  const clean = String(url || "").trim();
  try {
    const parsed = new URL(clean);
    if (parsed.protocol === "https:") {
      detectedIframeUrl = parsed.href;
      iframeBox.hidden = false;
      return;
    }
  } catch {
    // invalid URL
  }
  detectedIframeUrl = "";
  iframeBox.hidden = true;
}

function showMissingRequired(count, labels) {
  const n = Number(count) || 0;
  if (n <= 0) {
    missingBtn.hidden = true;
    missingBtn.textContent = "";
    return;
  }
  const preview = Array.isArray(labels) && labels.length > 0 ? ` (${labels.slice(0, 2).join(", ")})` : "";
  missingBtn.textContent = `${n} obligatoire${n > 1 ? "s" : ""} à compléter${preview} → Aller au 1er`;
  missingBtn.hidden = false;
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

function renderQuickCopyChips(profile, letter) {
  if (!profile || !profile.configured) {
    quickCopyBox.hidden = true;
    return;
  }
  const period =
    profile.start && profile.end
      ? `${profile.start} → ${profile.end}${profile.weeks ? ` (${profile.weeks} sem.)` : ""}`
      : profile.start || "";
  const entries = [
    ["Nom", profile.full_name],
    ["Email", profile.email],
    ["Tél", profile.phone],
    ["Ville", profile.city],
    ["LinkedIn", profile.linkedin_url],
    ["GitHub", profile.github_url],
    ["Portfolio", profile.portfolio_url],
    ["École", profile.school],
    ["Dates", period],
    ["Lettre", letter],
  ].filter(([, val]) => String(val || "").trim().length > 0);

  quickCopyGrid.textContent = "";
  for (const [label, value] of entries) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "chip";
    btn.textContent = label;
    btn.title = `Copier ${label}`;
    btn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(String(value));
        btn.classList.add("copied");
        btn.textContent = `✓ ${label}`;
        window.setTimeout(() => {
          btn.classList.remove("copied");
          btn.textContent = label;
        }, 1500);
      } catch {
        setStatus("Copie bloquée par le navigateur.", "err");
      }
    });
    quickCopyGrid.appendChild(btn);
  }
  quickCopyBox.hidden = entries.length === 0;
}

async function loadQuickCopy(offerId) {
  try {
    const res = await ext.runtime.sendMessage({
      type: "COPILOT_QUICK_COPY_DATA",
      offerId: offerId || "",
    });
    if (res && res.ok) {
      renderQuickCopyChips(res.profile, res.letter || "");
    }
  } catch {
    // non-fatal
  }
}

const CV_CATEGORY_TITLES = {
  stage: "Stages",
  alternance: "Alternances",
  job: "Jobs étudiants",
};
let storedPreferredCvId = "";
let storedPreferredCvCategory = "";

async function loadCvSlotSelector(savedId, legacyCategory = "") {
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

    const orderedCats = ["stage", "alternance", "job"];
    const multiCat = new Set(items.map((it) => String(it.category || ""))).size > 1;
    for (const cat of orderedCats) {
      const groupItems = items.filter((it) => String(it.category || "") === cat);
      if (!groupItems.length) continue;
      const parent = multiCat ? document.createElement("optgroup") : cvSlotSelect;
      if (multiCat) {
        parent.label = CV_CATEGORY_TITLES[cat] || cat;
        cvSlotSelect.appendChild(parent);
      }
      for (const item of groupItems) {
        const opt = document.createElement("option");
        opt.value = String(item.id || item.category || "");
        const displayName = item.name || item.label || item.category || "CV";
        const star = item.is_default ? " ★" : "";
        opt.textContent = `${displayName}${star} (${item.filename || "CV.pdf"})`;
        parent.appendChild(opt);
      }
    }

    const wantedId = String(savedId || "").trim();
    const wantedCat = ["stage", "alternance", "job"].includes(wantedId)
      ? wantedId
      : String(legacyCategory || "").trim();
    if (wantedId && items.some((it) => String(it.id || "") === wantedId)) {
      cvSlotSelect.value = wantedId;
    } else if (wantedCat && ["stage", "alternance", "job"].includes(wantedCat)) {
      const catDefault =
        items.find((it) => it.category === wantedCat && it.is_default) ||
        items.find((it) => it.category === wantedCat);
      cvSlotSelect.value = catDefault ? String(catDefault.id || catDefault.category || "auto") : "auto";
    } else {
      cvSlotSelect.value = "auto";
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

async function detectLoadedAtsFrame(tabId) {
  // Prefer top frame (frameId 0) to prevent cross-frame PII broadcast.
  try {
    const topInfo = await ext.tabs.sendMessage(tabId, { type: "EXTRACT_OFFER" }, { frameId: 0 });
    if (topInfo && topInfo.supported) {
      return { frameId: 0, info: topInfo };
    }
  } catch {
    // Top frame has no ATS content script; probe embedded ATS subframes via executeScript.
  }
  if (!ext.scripting || typeof ext.scripting.executeScript !== "function") {
    return null;
  }
  try {
    const probes = await ext.scripting.executeScript({
      target: { tabId, allFrames: true },
      func: () => Boolean(globalThis.__careerCopilotContentLoaded),
    });
    for (const entry of probes || []) {
      if (!entry || !entry.result || typeof entry.frameId !== "number" || entry.frameId === 0) {
        continue;
      }
      try {
        const subInfo = await ext.tabs.sendMessage(
          tabId,
          { type: "EXTRACT_OFFER" },
          { frameId: entry.frameId },
        );
        if (subInfo && subInfo.supported) {
          return { frameId: entry.frameId, info: subInfo };
        }
      } catch {
        // ignore subframe
      }
    }
  } catch {
    // host permission absent for subframe probing
  }
  return null;
}

async function initPopup() {
  const stored = await ext.storage.local.get([
    "apiBaseUrl",
    "apiToken",
    "lastOfferByUrl",
    "preferredCvId",
    "preferredCvCategory",
    "attachValidatedLetter",
  ]);
  apiUrlInput.value = stored.apiBaseUrl || DEFAULT_BASE_URL;
  apiTokenInput.value = stored.apiToken || "";
  attachLetterChk.checked = Boolean(stored.attachValidatedLetter);
  storedPreferredCvId = String(stored.preferredCvId || "").trim();
  storedPreferredCvCategory = String(stored.preferredCvCategory || "").trim();
  if (!stored.apiToken) {
    configBox.open = true;
  } else {
    void loadCvSlotSelector(storedPreferredCvId, storedPreferredCvCategory);
  }

  const tab = await getActiveTab();
  if (!tab || !tab.id) {
    badgeEl.textContent = "Aucun onglet";
    return;
  }
  currentTabId = tab.id;
  currentTabUrl = String(tab.url || "");
  currentTabTitle = String(tab.title || "").trim();
  const detected = await detectLoadedAtsFrame(tab.id);
  if (detected && detected.info) {
    const info = detected.info;
    targetFrameId = detected.frameId;
    currentOffer = info;
    isGenericPage = false;
    lastOfferId = (stored.lastOfferByUrl && info.url && stored.lastOfferByUrl[info.url]) || "";
    if (stored.apiToken) void loadQuickCopy(lastOfferId);
    if (info.externalFormUrl) showIframeBanner(info.externalFormUrl);
    const hasToken = Boolean(stored.apiToken);
    badgeEl.textContent = `${info.platform} détecté`;
    badgeEl.classList.add("active");
    letterOptWrap.hidden = false;
    prepareFillBtn.hidden = false;
    prepareFillBtn.disabled = !hasToken;
    profileFillBtn.className = "btn btn-secondary";
    profileFillBtn.textContent = "Pré-remplir seulement (sans importer l'offre)";
    profileFillBtn.disabled = !hasToken;
    declareBtn.hidden = false;
    declareBtn.disabled = !hasToken;
    if (!hasToken) {
      setStatus("Colle ta clé d'accès locale ci-dessus (Mon profil → Réglages avancés) pour activer le pré-remplissage.");
    }
    return;
  }

  if (stored.apiToken) void loadQuickCopy("");

  if (isHttpWebUrl(currentTabUrl)) {
    const hasToken = Boolean(stored.apiToken);
    isGenericPage = true;
    targetFrameId = 0;
    badgeEl.textContent = "Page carrière";
    badgeEl.classList.add("active");
    prepareFillBtn.hidden = false;
    prepareFillBtn.textContent = "Importer cette offre dans Career Copilot";
    prepareFillBtn.disabled = !hasToken;
    letterOptWrap.hidden = true;
    profileFillBtn.className = "btn btn-secondary";
    profileFillBtn.textContent = "Pré-remplir cette page (Profil + CV)";
    profileFillBtn.disabled = !hasToken;
    declareBtn.hidden = false;
    declareBtn.disabled = !hasToken;
    setStatus(
      hasToken
        ? "Importe cette offre en 1 clic (WTTJ, Indeed, HelloWork, LinkedIn, 1jeune1solution…) ou pré-remplis le formulaire."
        : "Colle ta clé d'accès locale ci-dessus (Mon profil → Réglages avancés) pour activer l'import et le pré-remplissage.",
    );
    return;
  }

  badgeEl.textContent = "Page système";
  setStatus("Ouvre une page d'offre ou un formulaire carrière http(s)://.");
}

cvSlotSelect.addEventListener("change", () => {
  storedPreferredCvId = cvSlotSelect.value || "auto";
  storedPreferredCvCategory = "auto";
  void ext.storage.local.set({
    preferredCvId: storedPreferredCvId,
    preferredCvCategory: "auto",
  });
});

attachLetterChk.addEventListener("change", () => {
  void ext.storage.local.set({ attachValidatedLetter: attachLetterChk.checked });
});

openIframeBtn.addEventListener("click", () => {
  if (!detectedIframeUrl) return;
  void ext.tabs.create({ url: detectedIframeUrl });
});

missingBtn.addEventListener("click", async () => {
  if (!currentTabId) return;
  try {
    const res = await ext.tabs.sendMessage(
      currentTabId,
      { type: "FOCUS_NEXT_MISSING" },
      { frameId: targetFrameId },
    );
    if (res && !res.found) {
      missingBtn.hidden = true;
      setStatus("Tous les champs obligatoires visibles sont complétés.", "ok");
    }
  } catch {
    // ignore
  }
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
    const prevStored = await ext.storage.local.get(["apiBaseUrl"]);
    if (prevStored.apiBaseUrl && prevStored.apiBaseUrl !== apiBaseUrl) {
      lastOfferId = "";
    }
    await ext.storage.local.set({ apiBaseUrl, apiToken });
    setStatus("Test de connexion…");
    const res = await ext.runtime.sendMessage({ type: "TEST_CONNECTION" });
    if (res && res.ok) {
      if (res.profileConfigured === false) {
        setStatus(
          `Connecté (${res.workspace} · v${res.version}) — pense à enregistrer ton profil dans Career Copilot.`,
          "err",
        );
      } else {
        setStatus(`Connecté (${res.workspace} · v${res.version})`, "ok");
        configBox.open = false;
        if (!prepareFillBtn.hidden) prepareFillBtn.disabled = false;
        if (isGenericPage || currentOffer) {
          profileFillBtn.disabled = false;
          declareBtn.disabled = false;
        }
        const prefStored = await ext.storage.local.get(["preferredCvId", "preferredCvCategory"]);
        storedPreferredCvId = String(prefStored.preferredCvId || storedPreferredCvId || "").trim();
        storedPreferredCvCategory = String(
          prefStored.preferredCvCategory || storedPreferredCvCategory || "",
        ).trim();
        void loadCvSlotSelector(storedPreferredCvId, storedPreferredCvCategory);
        void loadQuickCopy(lastOfferId);
      }
    } else {
      setStatus((res && res.error) || "Échec de connexion.", "err");
    }
  } catch (err) {
    setStatus(err instanceof Error ? err.message : "Échec de connexion.", "err");
  }
});

prepareFillBtn.addEventListener("click", async () => {
  if (!currentTabId) return;
  prepareFillBtn.disabled = true;
  setStatus("Import de l'offre + récupération de ton CV PDF…");
  try {
    let offerPayload = currentOffer;
    if (!offerPayload && isGenericPage) {
      await ext.scripting.executeScript({
        target: { tabId: currentTabId },
        files: ["content.js"],
      });
      const extracted = await ext.tabs.sendMessage(
        currentTabId,
        { type: "EXTRACT_OFFER" },
        { frameId: targetFrameId },
      );
      if (extracted && extracted.title) {
        offerPayload = extracted;
        currentOffer = extracted;
      }
    }
    if (!offerPayload) {
      throw new Error("Impossible d'extraire cette offre depuis la page active.");
    }
    const selectedCv = cvSlotWrap.hidden
      ? storedPreferredCvId || storedPreferredCvCategory || "auto"
      : cvSlotSelect.value || "auto";
    const cvCategory = ["stage", "alternance", "job"].includes(selectedCv) ? selectedCv : "auto";
    const prep = await ext.runtime.sendMessage({
      type: "COPILOT_PREPARE_AND_FETCH",
      offer: offerPayload,
      tabId: currentTabId,
      frameId: targetFrameId,
      cvId: selectedCv,
      cvCategory,
      attachValidatedLetter: attachLetterChk.checked,
    });
    if (!prep || !prep.ok) {
      throw new Error((prep && prep.error) || "Échec côté Career Copilot.");
    }
    lastOfferId = prep.offerId || "";
    void loadQuickCopy(lastOfferId);
    const fillRes =
      prep.fillRes ||
      (await ext.tabs.sendMessage(
        currentTabId,
        { type: "FILL_FORM", payload: prep },
        { frameId: targetFrameId },
      ));
    if (fillRes && fillRes.externalFormUrl) showIframeBanner(fillRes.externalFormUrl);
    showMissingRequired(
      fillRes && fillRes.missingRequiredCount,
      fillRes && fillRes.missingRequiredLabels,
    );
    const fieldsCount =
      (fillRes && typeof fillRes.filledCount === "number"
        ? fillRes.filledCount
        : fillRes && fillRes.filledFields && fillRes.filledFields.length) || 0;
    const attachedCv = Boolean(fillRes && fillRes.attachedCv);
    const attachedLetter = Boolean(fillRes && fillRes.attachedLetter);
    const scanned = (fillRes && fillRes.scannedInputs) || 0;
    if (fillRes && fillRes.profileConfigured === false) {
      setStatus(
        "Enregistre d'abord ton profil dans Career Copilot (onglet Mon profil) avant de pré-remplir.",
        "err",
      );
    } else if (fieldsCount === 0 && !attachedCv && !attachedLetter) {
      quickCopyBox.open = true;
      setStatus(
        `Aucun champ détecté ici (${scanned} examiné(s)). Ouvre le formulaire « Postuler » ou utilise Copie express ci-dessous.`,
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
    const selectedCv = cvSlotWrap.hidden
      ? storedPreferredCvId || storedPreferredCvCategory || "auto"
      : cvSlotSelect.value || "auto";
    const cvCategory = ["stage", "alternance", "job"].includes(selectedCv) ? selectedCv : "auto";
    const res = await ext.runtime.sendMessage({
      type: "COPILOT_PROFILE_ONLY",
      includeCv: true,
      cvId: selectedCv,
      cvCategory,
      tabTitle: currentTabTitle,
      tabUrl: currentTabUrl,
    });
    if (!res || !res.ok) {
      throw new Error((res && res.error) || "Impossible de lire le profil.");
    }
    renderQuickCopyChips(res.profile, "");
    const fillPayload = {
      profile: res.profile,
      cvPdfBase64: res.cvPdfBase64 || "",
      cvFilename: res.cvFilename || "",
    };
    const fillRes = await ext.tabs.sendMessage(
      currentTabId,
      { type: "FILL_FORM", payload: fillPayload },
      { frameId: targetFrameId },
    );
    if (fillRes && fillRes.externalFormUrl) showIframeBanner(fillRes.externalFormUrl);
    showMissingRequired(
      fillRes && fillRes.missingRequiredCount,
      fillRes && fillRes.missingRequiredLabels,
    );
    const fieldsCount =
      (fillRes && typeof fillRes.filledCount === "number"
        ? fillRes.filledCount
        : fillRes && fillRes.filledFields && fillRes.filledFields.length) || 0;
    const attachedCv = Boolean(fillRes && fillRes.attachedCv);
    const scanned = (fillRes && fillRes.scannedInputs) || 0;
    if (fillRes && fillRes.profileConfigured === false) {
      const targetUrl = (apiUrlInput.value || DEFAULT_BASE_URL).trim();
      setStatus(
        `Profil non configuré sur ${targetUrl}. Enregistre ton profil ou vérifie que Career Copilot est bien lancé.`,
        "err",
      );
    } else if (fieldsCount === 0 && !attachedCv) {
      quickCopyBox.open = true;
      setStatus(
        detectedIframeUrl
          ? "Formulaire détecté dans une fenêtre externe : ouvre-le en plein écran ci-dessus."
          : `0 champ détecté (${scanned}). Ouvre le formulaire ou utilise Copie express ci-dessous.`,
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
  const urlToDeclare = (currentOffer && currentOffer.url) || currentTabUrl;
  if (!urlToDeclare) return;
  declareBtn.disabled = true;
  setStatus("Enregistrement dans Suivi & Relances…");
  try {
    const res = await ext.runtime.sendMessage({
      type: "COPILOT_DECLARE_APPLIED",
      offerId: lastOfferId,
      url: urlToDeclare,
      title: (currentOffer && currentOffer.title) || currentTabTitle,
      company: (currentOffer && currentOffer.company) || "",
      platform: (currentOffer && currentOffer.platform) || "web",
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
