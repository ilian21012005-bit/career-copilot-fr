"use strict";

const ext = globalThis.browser || globalThis.chrome;

function detectPlatform() {
  const host = (window.location.hostname || "").toLowerCase();
  if (host === "jobs.smartrecruiters.com" || host === "careers.smartrecruiters.com" || host.endsWith(".smartrecruiters.com")) return "smartrecruiters";
  if (host.endsWith(".greenhouse.io") || host === "greenhouse.io") return "greenhouse";
  if (host.endsWith(".lever.co") || host === "lever.co") return "lever";
  if (host.endsWith(".ashbyhq.com") || host === "ashbyhq.com") return "ashby";
  if (host.endsWith(".teamtailor.com")) return "teamtailor";
  if (host.endsWith(".recruitee.com")) return "recruitee";
  return "";
}

function cleanText(raw, limit = 15000) {
  return String(raw || "")
    .replace(/\u00a0/g, " ")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
    .slice(0, limit);
}

function extractOfferFromDom() {
  const platform = detectPlatform();
  const h1 = document.querySelector("h1");
  const titleFromDoc = document.title.split(/\s[-|·]\s/)[0] || document.title;
  const title = cleanText((h1 && h1.textContent) || titleFromDoc, 190);

  let company = "";
  const parts = window.location.pathname.split("/").filter(Boolean);
  if (platform === "smartrecruiters" || platform === "greenhouse" || platform === "lever" || platform === "ashby") {
    company = parts[0] || "";
  } else if (platform === "teamtailor" || platform === "recruitee") {
    company = window.location.hostname.split(".")[0] || "";
  }
  company = company.replace(/[-_]+/g, " ").trim();

  const mainEl = document.querySelector("main, [role='main'], .posting, .content, article") || document.body;
  const text = cleanText(mainEl ? mainEl.innerText : "", 15000);

  return {
    supported: Boolean(platform),
    platform,
    url: window.location.href,
    title,
    company,
    text,
  };
}

function isEditableInput(el) {
  if (!el || el.disabled || el.readOnly) return false;
  if (el.hidden || el.getAttribute("aria-hidden") === "true") return false;
  if (el.offsetParent === null || window.getComputedStyle(el).visibility === "hidden") return false;
  const tag = el.tagName.toLowerCase();
  if (tag === "textarea") return true;
  if (tag !== "input") return false;
  const type = String(el.type || "text").toLowerCase();
  return !["hidden", "password", "submit", "button", "reset", "checkbox", "radio", "file", "image"].includes(type);
}

function fieldHintText(el) {
  const bits = [
    el.name || "",
    el.id || "",
    el.getAttribute("autocomplete") || "",
    el.getAttribute("placeholder") || "",
    el.getAttribute("aria-label") || "",
    el.getAttribute("data-testid") || "",
  ];
  if (el.id) {
    const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
    if (lbl) bits.push(lbl.textContent || "");
  }
  const wrappingLabel = el.closest("label");
  if (wrappingLabel) bits.push(wrappingLabel.textContent || "");
  const container = el.closest("div, fieldset, li");
  if (container) {
    const lblEl = container.querySelector("label");
    if (lblEl && lblEl.textContent) bits.push(lblEl.textContent);
  }
  return bits.join(" ").toLowerCase();
}

function setNativeValue(el, value) {
  const proto = el.tagName.toLowerCase() === "textarea"
    ? window.HTMLTextAreaElement.prototype
    : window.HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  if (descriptor && descriptor.set) {
    descriptor.set.call(el, value);
  } else {
    el.value = value;
  }
  el.dispatchEvent(new Event("input", { bubbles: true }));
  el.dispatchEvent(new Event("change", { bubbles: true }));
}

function matchProfileField(el, hint, profile, letter) {
  const tag = el.tagName.toLowerCase();
  if (tag === "textarea") {
    if (
      letter &&
      /(cover|letter|lettre|motivation|message|why|pourquoi|presentation|note)/.test(hint)
    ) {
      return { key: "letter", value: letter };
    }
    return null;
  }
  if (/e[-_ ]?mail|courriel/.test(hint)) return { key: "email", value: profile.email };
  if (/(\bphone\b|\bmobile\b|\btel\b|\bt[eé]l[eé]phone\b)/.test(hint)) return { key: "phone", value: profile.phone };
  if (/linkedin/.test(hint)) return { key: "linkedin", value: profile.linkedin_url };
  if (/(github|gitlab|portfolio|site personnel)/.test(hint)) {
    return { key: "github", value: profile.github_url || profile.linkedin_url };
  }
  if (/first[-_ ]?name|given[-_ ]?name|pr[eé]nom/.test(hint)) {
    return { key: "first_name", value: profile.first_name };
  }
  if (
    (/full[-_ ]?name|nom complet|nom et pr[eé]nom|candidat/.test(hint) || /\bname\b/.test(hint)) &&
    !/(last[-_ ]?name|family[-_ ]?name|surname|company|entreprise|school|[eé]cole|organisation)/.test(hint)
  ) {
    return { key: "full_name", value: profile.full_name };
  }
  if (/last[-_ ]?name|family[-_ ]?name|surname|\bnom\b/.test(hint)) {
    return { key: "last_name", value: profile.last_name };
  }
  if (/(^|[^a-z])(city|ville|location|lieu)([^a-z]|$)/.test(hint) && !/relocat/.test(hint)) {
    return { key: "city", value: profile.city };
  }
  if (/school|[eé]cole|universit/.test(hint)) return { key: "school", value: profile.school };
  return null;
}

function attachPdfToFileInput(cvPdfBase64, cvFilename) {
  if (!cvPdfBase64) return false;
  const fileInputs = Array.from(document.querySelectorAll('input[type="file"]'));
  const target =
    fileInputs.find((inp) => /cv|resume|curriculum/i.test(fieldHintText(inp))) ||
    (fileInputs.length === 1 && !/letter|lettre|cover|photo|avatar/i.test(fieldHintText(fileInputs[0]))
      ? fileInputs[0]
      : null);
  if (!target) return false;

  const raw = atob(cvPdfBase64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) {
    bytes[i] = raw.charCodeAt(i);
  }
  const file = new File([bytes], cvFilename || "CV-Career-Copilot.pdf", {
    type: "application/pdf",
  });
  const dt = new DataTransfer();
  dt.items.add(file);
  target.files = dt.files;
  target.dispatchEvent(new Event("input", { bubbles: true }));
  target.dispatchEvent(new Event("change", { bubbles: true }));
  return true;
}

function fillAtsForm(payload) {
  const profile = (payload && payload.profile) || {};
  const letter = String((payload && payload.letter) || "");
  const filledFields = [];

  // Human-in-the-loop only: fills fields & attaches PDF, NEVER clicks Submit/Send.
  const inputs = Array.from(document.querySelectorAll("input, textarea"));
  for (const el of inputs) {
    if (!isEditableInput(el)) continue;
    const hint = fieldHintText(el);
    const match = matchProfileField(el, hint, profile, letter);
    if (!match || !match.value) continue;
    if (!String(el.value || "").trim()) {
      setNativeValue(el, String(match.value));
      filledFields.push(match.key);
    }
  }

  let attachedCv = false;
  if (payload && payload.cvPdfBase64) {
    try {
      attachedCv = attachPdfToFileInput(payload.cvPdfBase64, payload.cvFilename);
    } catch {
      attachedCv = false;
    }
  }

  return {
    ok: true,
    platform: detectPlatform(),
    filledFields: Array.from(new Set(filledFields)),
    attachedCv,
  };
}

ext.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!sender || sender.id !== ext.runtime.id) return false;
  if (!msg || !msg.type) return false;
  if (msg.type === "EXTRACT_OFFER") {
    sendResponse(extractOfferFromDom());
    return false;
  }
  if (msg.type === "FILL_FORM") {
    sendResponse(fillAtsForm(msg.payload));
    return false;
  }
  return false;
});
