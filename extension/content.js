(() => {
"use strict";

if (globalThis.__careerCopilotContentLoaded) {
  return;
}
globalThis.__careerCopilotContentLoaded = true;

const ext = globalThis.browser || globalThis.chrome;

function detectPlatform() {
  const host = (window.location.hostname || "").toLowerCase();
  if (
    host === "jobs.smartrecruiters.com" ||
    host === "careers.smartrecruiters.com" ||
    host.endsWith(".smartrecruiters.com")
  ) {
    return "smartrecruiters";
  }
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

/**
 * Recursively collect elements matching `selector` across Document, open ShadowRoots, and same-origin iframes.
 */
function queryAllDeep(root, selector, out = [], seen = new Set()) {
  if (!root || seen.has(root)) return out;
  seen.add(root);
  if (typeof root.querySelectorAll === "function") {
    for (const matched of root.querySelectorAll(selector)) {
      out.push(matched);
    }
    for (const node of root.querySelectorAll("*")) {
      if (node.shadowRoot) {
        queryAllDeep(node.shadowRoot, selector, out, seen);
      }
      if (node.tagName === "IFRAME") {
        try {
          if (node.contentDocument) {
            queryAllDeep(node.contentDocument, selector, out, seen);
          }
        } catch {
          // Cross-origin iframe ignored
        }
      }
    }
  }
  return out;
}

function collectDeepText(root, chunks = [], seen = new Set(), budget = { left: 16000 }) {
  if (!root || seen.has(root) || budget.left <= 0) return chunks;
  seen.add(root);
  const children = root.childNodes || [];
  for (const child of children) {
    if (budget.left <= 0) break;
    if (child.nodeType === Node.TEXT_NODE) {
      const txt = String(child.textContent || "").trim();
      if (txt) {
        chunks.push(txt);
        budget.left -= txt.length + 1;
      }
    } else if (child.nodeType === Node.ELEMENT_NODE) {
      const tag = child.tagName.toLowerCase();
      if (["script", "style", "noscript", "svg", "template"].includes(tag)) continue;
      if (child.shadowRoot) {
        collectDeepText(child.shadowRoot, chunks, seen, budget);
      }
      collectDeepText(child, chunks, seen, budget);
    }
  }
  return chunks;
}

function readElementTextDeep(el) {
  if (!el) return "";
  if (el.tagName && el.tagName.toLowerCase() === "slot" && typeof el.assignedNodes === "function") {
    return el
      .assignedNodes({ flatten: true })
      .map((n) =>
        n.nodeType === Node.ELEMENT_NODE ? readElementTextDeep(n) : String(n.textContent || ""),
      )
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
  }
  if (el.querySelectorAll && el.querySelectorAll("slot").length > 0) {
    const parts = [];
    for (const child of el.childNodes || []) {
      if (child.nodeType === Node.TEXT_NODE) {
        parts.push(String(child.textContent || ""));
      } else if (child.nodeType === Node.ELEMENT_NODE) {
        parts.push(readElementTextDeep(child));
      }
    }
    return parts.join(" ").replace(/\s+/g, " ").trim();
  }
  return String(el.textContent || "").replace(/\s+/g, " ").trim();
}

function extractSmartRecruitersCompany(parts) {
  const companyIdx = parts.findIndex((p) => p.toLowerCase() === "company");
  if (companyIdx !== -1 && parts[companyIdx + 1]) {
    return parts[companyIdx + 1];
  }
  try {
    const params = new URLSearchParams(window.location.search || "");
    const dcr = params.get("dcr_ci") || params.get("company");
    if (dcr) return dcr;
  } catch {
    // ignore invalid search string
  }
  if (parts[0] && parts[0].toLowerCase() !== "oneclick-ui") {
    return parts[0];
  }
  return "";
}

function isVisibleNode(el) {
  if (!el || el.hidden || el.getAttribute("aria-hidden") === "true") return false;
  const style = window.getComputedStyle(el);
  if (style.display === "none" || style.visibility === "hidden" || style.opacity === "0") {
    return false;
  }
  const rect = el.getBoundingClientRect();
  return rect.width > 0 || rect.height > 0 || el.offsetParent !== null;
}

const IFRAME_IGNORE_RE =
  /(recaptcha|hcaptcha|turnstile|google\.com|googletagmanager|doubleclick|youtube|vimeo|facebook|twitter|intercom|crisp|zendesk|onetrust|cookie|consent|didomi|axeptio|stripe|datadog)/i;
const IFRAME_CAREER_HOST_RE =
  /(?:^|\.)(?:greenhouse\.io|lever\.co|ashbyhq\.com|smartrecruiters\.com|teamtailor\.com|recruitee\.com|taleez\.com|flatchr\.io|talent-?soft\.com|myworkdayjobs\.com|bamboohr\.com|workable\.com|breezy\.hr|jobvite\.com|icims\.com|welcometothejungle\.com)$/i;

function detectExternalFormIframe() {
  const frames = queryAllDeep(document, "iframe[src]");
  for (const frame of frames) {
    const rawSrc = String(frame.getAttribute("src") || "").trim();
    if (!rawSrc.startsWith("https://")) continue;
    try {
      const parsed = new URL(rawSrc);
      if (parsed.protocol !== "https:") continue;
      if (IFRAME_IGNORE_RE.test(parsed.hostname)) continue;
      if (parsed.origin === window.location.origin) continue;
      const rect = frame.getBoundingClientRect();
      if (rect.width < 120 || rect.height < 120) continue;
      if (IFRAME_CAREER_HOST_RE.test(parsed.hostname)) {
        return parsed.href;
      }
    } catch {
      // ignore invalid iframe URL
    }
  }
  return "";
}

function extractJsonLdJobPosting() {
  const scripts = document.querySelectorAll('script[type="application/ld+json"]');
  const stack = [];
  for (const sc of scripts) {
    try {
      const parsed = JSON.parse(sc.textContent || "");
      if (Array.isArray(parsed)) stack.push(...parsed);
      else if (parsed && typeof parsed === "object") stack.push(parsed);
    } catch {
      // ignore malformed JSON-LD blocks
    }
  }
  while (stack.length) {
    const node = stack.shift();
    if (!node || typeof node !== "object") continue;
    const rawType = node["@type"];
    const types = Array.isArray(rawType) ? rawType : [rawType];
    if (types.some((t) => String(t || "").toLowerCase() === "jobposting")) {
      const org = node.hiringOrganization;
      const company =
        typeof org === "string"
          ? org
          : org && typeof org === "object"
            ? String(org.name || org.legalName || "")
            : "";
      const loc = Array.isArray(node.jobLocation) ? node.jobLocation[0] : node.jobLocation;
      const addr = loc && typeof loc === "object" ? loc.address : null;
      const city =
        addr && typeof addr === "object"
          ? String(addr.addressLocality || addr.addressRegion || "")
          : "";
      const desc = String(node.description || "").replace(/<[^>]+>/g, " ");
      return {
        title: cleanText(String(node.title || ""), 190),
        company: cleanText(company, 120),
        city: cleanText(city, 80),
        text: cleanText(desc, 15000),
      };
    }
    if (Array.isArray(node["@graph"])) stack.push(...node["@graph"]);
  }
  return null;
}

function extractOfferFromDom() {
  const platform = detectPlatform();
  const ld = extractJsonLdJobPosting();
  const headings = queryAllDeep(
    document,
    ".posting-headline h2, h1, [data-test='job-title'], .job-title",
  );
  const firstHeading = headings.find((h) => {
    if (!isVisibleNode(h)) return false;
    const txt = cleanText(readElementTextDeep(h), 190);
    return txt.length >= 3 && !/(internet explorer|browser.*no longer supported|navigateur.*obsol)/i.test(txt);
  });
  const titleFromDoc = document.title.split(/\s[-|·]\s/)[0] || document.title;
  const title = cleanText(
    (ld && ld.title) || (firstHeading && readElementTextDeep(firstHeading)) || titleFromDoc,
    190,
  );

  let company = (ld && ld.company) || "";
  if (!company) {
    const parts = window.location.pathname.split("/").filter(Boolean);
    if (platform === "smartrecruiters") {
      company = extractSmartRecruitersCompany(parts);
    } else if (platform === "greenhouse" || platform === "lever" || platform === "ashby") {
      company = parts[0] || "";
    } else if (platform === "teamtailor" || platform === "recruitee") {
      company = window.location.hostname.split(".")[0] || "";
    }
    company = company.replace(/[-_]+/g, " ").trim();
  }
  if (!company) {
    const ogSite = document.querySelector('meta[property="og:site_name"]');
    company = cleanText(ogSite ? ogSite.getAttribute("content") || "" : "", 120);
  }

  const mainEl =
    document.querySelector("main, [role='main'], .posting, .content, article") || document.body;
  let text = cleanText(mainEl ? mainEl.innerText : "", 15000);
  if (text.length < 120 && document.body) {
    text = cleanText(collectDeepText(document.body).join(" "), 15000);
  }
  if (ld && ld.text && ld.text.length > text.length) {
    text = ld.text;
  }

  return {
    supported: Boolean(platform || ld),
    platform: platform || (ld ? "jsonld" : ""),
    url: window.location.href,
    title,
    company,
    city: (ld && ld.city) || "",
    text,
    externalFormUrl: detectExternalFormIframe(),
  };
}

function isEditableInput(el) {
  if (!el || el.disabled || el.readOnly) return false;
  if (el.hidden || el.getAttribute("aria-hidden") === "true") return false;
  const tag = el.tagName.toLowerCase();
  if (tag !== "textarea" && tag !== "input") return false;
  if (tag === "input") {
    const type = String(el.type || "text").toLowerCase();
    if (
      [
        "hidden",
        "password",
        "submit",
        "button",
        "reset",
        "checkbox",
        "radio",
        "file",
        "image",
        "search",
      ].includes(type)
    ) {
      return false;
    }
    const role = String(el.getAttribute("role") || "").toLowerCase();
    const hasPopup = String(el.getAttribute("aria-haspopup") || "").toLowerCase();
    const autoComp = String(el.getAttribute("aria-autocomplete") || "").toLowerCase();
    if (role === "combobox" || hasPopup === "listbox" || autoComp === "list") {
      return false;
    }
  }
  const style = window.getComputedStyle(el);
  if (style.display === "none" || style.visibility === "hidden") return false;
  const rect = el.getBoundingClientRect();
  if (style.opacity === "0" && rect.width <= 2 && rect.height <= 2) return false;
  return rect.width > 0 || rect.height > 0 || el.offsetParent !== null;
}

function readNodeAttrs(el) {
  if (!el || typeof el.getAttribute !== "function") return [];
  const attrs = [
    el.getAttribute("name") || "",
    el.getAttribute("id") || "",
    el.getAttribute("autocomplete") || "",
    el.getAttribute("placeholder") || "",
    el.getAttribute("aria-label") || "",
    el.getAttribute("label") || "",
    el.getAttribute("data-testid") || "",
    el.getAttribute("data-test") || "",
    el.getAttribute("formcontrolname") || "",
    el.getAttribute("title") || "",
  ];
  const tag = (el.tagName || "").toLowerCase();
  if (tag.includes("-")) attrs.push(tag);
  return attrs.filter(Boolean);
}

function readLabelsInRoot(el, root) {
  const bits = [];
  if (!root || typeof root.querySelector !== "function") return bits;
  if (el.id) {
    try {
      const lbl = root.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      const txt = readElementTextDeep(lbl);
      if (txt) bits.push(txt);
    } catch {
      // ignore invalid selector
    }
  }
  const labelledBy = el.getAttribute("aria-labelledby") || "";
  for (const refId of labelledBy.split(/\s+/).filter(Boolean)) {
    try {
      const refEl = root.getElementById
        ? root.getElementById(refId)
        : root.querySelector(`#${CSS.escape(refId)}`);
      const txt = readElementTextDeep(refEl);
      if (txt) bits.push(txt);
    } catch {
      // ignore
    }
  }
  return bits;
}

function composedParent(node) {
  if (!node) return null;
  if (node.assignedSlot) return node.assignedSlot;
  if (node.parentElement) return node.parentElement;
  const root = node.getRootNode ? node.getRootNode() : null;
  if (root && root.host && root.host !== node) return root.host;
  return null;
}

function countControlsDeep(container) {
  if (!container) return 0;
  let count = 0;
  for (const ctrl of queryAllDeep(container, "input, textarea")) {
    const tag = ctrl.tagName.toLowerCase();
    if (tag === "input" && String(ctrl.type || "text").toLowerCase() === "hidden") continue;
    count += 1;
    if (count > 3) return count;
  }
  return count;
}

function readPrevLabelText(node) {
  const prev = node && node.previousElementSibling;
  if (!prev) return "";
  // Never steal a label from a previous sibling that wraps another form control
  if (prev.querySelector && prev.querySelector("input, textarea, select")) {
    return "";
  }
  const tag = prev.tagName.toLowerCase();
  const isLabelLike =
    tag === "label" ||
    tag === "legend" ||
    tag.endsWith("-label") ||
    /\blabel\b/i.test(String(prev.className || ""));
  if (isLabelLike) {
    const txt = readElementTextDeep(prev);
    return txt.length > 0 && txt.length <= 80 ? txt : "";
  }
  // Handle wrapped label containers (e.g. <div class="sc-xyz"><label>Prénom*</label></div>)
  if (prev.querySelector) {
    const nested = prev.querySelector("label, legend, [part='label'], spl-label");
    if (nested) {
      const txt = readElementTextDeep(nested);
      if (txt.length > 0 && txt.length <= 80) return txt;
    }
    if (
      ["div", "span", "p", "header"].includes(tag) &&
      !prev.querySelector("input, textarea, select, button")
    ) {
      const txt = readElementTextDeep(prev);
      if (txt.length > 0 && txt.length <= 60 && !/(requis|required|invalide|invalid|erreur|error)/i.test(txt)) {
        return txt;
      }
    }
  }
  return "";
}

/**
 * Collect ordered hint tiers from closest (the input itself) to outer single-field wrappers
 * across Shadow DOM and `<slot>` boundaries so adjacent fields never bleed into each other.
 */
function collectHintTiers(el) {
  const tiers = [];
  const pushTier = (bits) => {
    const joined = bits.join(" ").replace(/\s+/g, " ").trim().toLowerCase();
    if (joined && tiers[tiers.length - 1] !== joined) {
      tiers.push(joined);
    }
  };

  // Tier 0: input itself + explicit label[for] / aria-labelledby / wrapping <label>
  const ownBits = [...readNodeAttrs(el)];
  const ownRoot = el.getRootNode ? el.getRootNode() : document;
  ownBits.push(...readLabelsInRoot(el, ownRoot));
  const wrappingLabel = el.closest ? el.closest("label") : null;
  if (wrappingLabel) {
    const txt = readElementTextDeep(wrappingLabel);
    if (txt) ownBits.push(txt);
  }
  const prevOwn = readPrevLabelText(el);
  if (prevOwn) ownBits.push(prevOwn);
  pushTier(ownBits);

  // Walk composed parents (parentElement -> assignedSlot -> shadowRoot.host) one hop at a time
  let cursor = composedParent(el);
  const visited = new Set([el]);
  for (let depth = 0; depth < 10 && cursor; depth += 1) {
    if (visited.has(cursor)) break;
    visited.add(cursor);

    const tag = (cursor.tagName || "").toLowerCase();
    if (tag === "form" || tag === "body" || tag === "html") break;

    const isPhoneWidget = /phone|tel/i.test(tag) || /phone|tel/i.test(String(cursor.className || ""));
    const ctrlCount = countControlsDeep(cursor);
    const maxControls = isPhoneWidget ? 2 : 1;

    const tierBits = [...readNodeAttrs(cursor)];
    const curRoot = cursor.getRootNode ? cursor.getRootNode() : document;
    tierBits.push(...readLabelsInRoot(cursor, curRoot));

    if (ctrlCount <= maxControls) {
      const prevTxt = readPrevLabelText(cursor);
      if (prevTxt) tierBits.push(prevTxt);

      if (cursor.querySelectorAll) {
        const directLabels = Array.from(
          cursor.querySelectorAll(
            ":scope > label, :scope > legend, :scope > [slot='label'], :scope > [part='label'], :scope > .label, :scope > spl-label",
          ),
        );
        const containerLabels =
          directLabels.length > 0
            ? directLabels
            : Array.from(cursor.querySelectorAll("label, legend, [part='label'], spl-label"));
        if (containerLabels.length === 1) {
          const txt = readElementTextDeep(containerLabels[0]);
          if (txt && txt.length <= 80) tierBits.push(txt);
        }
      }
      if (cursor.shadowRoot) {
        const shadowLabels = Array.from(
          cursor.shadowRoot.querySelectorAll("label, [part='label'], .label, legend, spl-label"),
        );
        if (shadowLabels.length === 1) {
          const txt = readElementTextDeep(shadowLabels[0]);
          if (txt && txt.length <= 80) tierBits.push(txt);
        }
      }
    }

    pushTier(tierBits);

    // Stop climbing once we reach a multi-field row/section container
    if (ctrlCount > maxControls) break;
    cursor = composedParent(cursor);
  }

  return tiers;
}

function setNativeValue(el, value) {
  const win = el.ownerDocument && el.ownerDocument.defaultView ? el.ownerDocument.defaultView : window;
  const proto =
    el.tagName.toLowerCase() === "textarea"
      ? win.HTMLTextAreaElement.prototype
      : win.HTMLInputElement.prototype;
  const descriptor = Object.getOwnPropertyDescriptor(proto, "value");
  try {
    el.focus();
  } catch {
    // ignore focus failure
  }
  if (descriptor && descriptor.set) {
    descriptor.set.call(el, value);
  } else {
    el.value = value;
  }
  try {
    el.dispatchEvent(
      new InputEvent("input", {
        bubbles: true,
        composed: true,
        data: value,
        inputType: "insertText",
      }),
    );
  } catch {
    el.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
  }
  el.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
  el.dispatchEvent(new FocusEvent("blur", { bubbles: false, composed: true }));
  el.dispatchEvent(new FocusEvent("focusout", { bubbles: true, composed: true }));
}

function hasSeparatePhoneCountryCode(el, allHints) {
  if (/(country[-_ ]?code|dial[-_ ]?code|phone[-_ ]?field|spl-phone)/.test(allHints)) {
    return true;
  }
  let cursor = composedParent(el);
  for (let i = 0; i < 6 && cursor; i += 1) {
    const tag = (cursor.tagName || "").toLowerCase();
    if (/phone|tel/.test(tag)) return true;
    if (countControlsDeep(cursor) > 2) break;
    const txt = readElementTextDeep(cursor);
    if (/\+\d{1,3}\b/.test(txt)) return true;
    cursor = composedParent(cursor);
  }
  return false;
}

function formatPhoneForField(el, allHints, rawPhone) {
  const clean = String(rawPhone || "").trim();
  if (!clean) return "";
  if (hasSeparatePhoneCountryCode(el, allHints)) {
    return clean.replace(/^\s*(?:\+33|0033)\s*(?:\(0\)|0)?\s*/, "0");
  }
  return clean;
}

function isDialCodeInput(el, ownTier) {
  if (/(country[-_ ]?code|dial[-_ ]?code|calling[-_ ]?code|prefix|indicatif|code pays)/.test(ownTier)) {
    return true;
  }
  const placeholder = String(el.getAttribute("placeholder") || "").trim();
  if (/^\+\d{1,3}$/.test(placeholder)) return true;
  if (el.maxLength > 0 && el.maxLength <= 5 && /^\+?\d*$/.test(placeholder)) return true;
  return false;
}

function matchByHintText(el, hint, allHints, profile, letter) {
  const tag = el.tagName.toLowerCase();
  const type = String(el.type || "text").toLowerCase();

  if (tag === "textarea") {
    if (
      letter &&
      !hint.includes("?") &&
      /(cover[-_ ]?letter|lettre\s+de\s+motivation|motivation\s+letter|\blettre\b|message\s+au\s+recruteur|message\s+de\s+motivation|hiring\s+manager|note\s+to\s+recruiter)/.test(
        hint,
      )
    ) {
      return { key: "letter", value: letter };
    }
    return null;
  }

  if (type === "email" || /e[-_ ]?mail|courriel/.test(hint)) {
    return { key: "email", value: profile.email };
  }
  if (
    type === "tel" ||
    /(\bphone\b|\bmobile\b|\btel\b|t[eé]l[eé]phone|phone[-_ ]?number)/.test(hint)
  ) {
    return { key: "phone", value: formatPhoneForField(el, allHints, profile.phone) };
  }
  if (/linkedin/.test(hint)) {
    return { key: "linkedin", value: profile.linkedin_url };
  }
  if (/(github|gitlab)/.test(hint)) {
    return { key: "github", value: profile.github_url || profile.portfolio_url || profile.linkedin_url };
  }
  if (/(portfolio|site web|site personnel|website)/.test(hint)) {
    return {
      key: "portfolio",
      value: profile.portfolio_url || profile.github_url || profile.linkedin_url,
    };
  }
  if (/first[-_ ]?name|given[-_ ]?name|pr[eé]nom/.test(hint)) {
    return { key: "first_name", value: profile.first_name };
  }
  if (/last[-_ ]?name|family[-_ ]?name|surname|nom de famille/.test(hint)) {
    return { key: "last_name", value: profile.last_name };
  }
  if (
    (/full[-_ ]?name|nom complet|nom et pr[eé]nom|candidat/.test(hint) || /\bname\b/.test(hint)) &&
    !/(last[-_ ]?name|family[-_ ]?name|surname|company|entreprise|school|[eé]cole|organisation|file|fichier|poste|titre|title|job|dipl[oô]me|degree|soci[eé]t[eé]|employeur|employer|universit)/.test(
      hint,
    )
  ) {
    return { key: "full_name", value: profile.full_name };
  }
  if (
    /\bnom\b/.test(hint) &&
    !/(pr[eé]nom|entreprise|company|[eé]cole|school|fichier|poste|titre|title|job|dipl[oô]me|degree|soci[eé]t[eé]|employeur|employer|universit)/.test(
      hint,
    )
  ) {
    return { key: "last_name", value: profile.last_name };
  }
  if (
    /(^|[^a-zà-ÿ])(city|ville|location|localisation|lieu|commune)([^a-zà-ÿ]|$)/.test(hint) &&
    !/relocat|country|pays/.test(hint)
  ) {
    return { key: "city", value: profile.city };
  }
  if (/school|[eé]cole|universit|[eé]tablissement/.test(hint)) {
    return { key: "school", value: profile.school };
  }
  return null;
}

function matchProfileField(el, tiers, profile, letter) {
  const ownTier = tiers[0] || "";
  if (isDialCodeInput(el, ownTier)) return null;
  // Never guess answers to recruiter screening questions (e.g. "Does your school provide...?")
  if (ownTier.includes("?")) return null;
  const allHints = tiers.join(" ");
  for (const tier of tiers) {
    const hit = matchByHintText(el, tier, allHints, profile, letter);
    if (hit) return hit;
  }
  // Fallback on native input type even when no textual hint exists
  const type = String(el.type || "text").toLowerCase();
  if (type === "email") return { key: "email", value: profile.email };
  if (type === "tel") return { key: "phone", value: formatPhoneForField(el, allHints, profile.phone) };
  return null;
}

function collectFileInputHint(inp) {
  const tiers = collectHintTiers(inp);
  const extra = [];
  let cursor = composedParent(inp);
  for (let i = 0; i < 4 && cursor; i += 1) {
    const tag = (cursor.tagName || "").toLowerCase();
    if (tag === "form" || tag === "body") break;
    const txt = readElementTextDeep(cursor);
    if (txt && txt.length <= 220) {
      extra.push(txt);
    }
    cursor = composedParent(cursor);
  }
  return [...tiers, ...extra].join(" ").replace(/\s+/g, " ").trim().toLowerCase();
}

function isImageOnlyFileInput(inp, hint) {
  const accept = String(inp.getAttribute("accept") || "").toLowerCase();
  if (accept && accept.includes("image/") && !accept.includes("pdf") && !accept.includes("doc")) {
    return true;
  }
  return /(avatar|photo|picture|portrait|profile[-_ ]?image|headshot)/.test(hint);
}

function isCoverLetterOwnHint(ownHint) {
  return /(cover[-_ ]?letter|lettre|motivation)/.test(ownHint) && !/(cv|resume|curriculum)/.test(ownHint);
}

function isCoverLetterFileInput(inp, fullHint) {
  const ownHint = collectHintTiers(inp).slice(0, 2).join(" ").toLowerCase();
  if (isCoverLetterOwnHint(ownHint)) return true;
  if (/(cv|resume|curriculum)/.test(ownHint)) return false;
  return isCoverLetterOwnHint(fullHint);
}

function base64ToPdfFile(b64, filename) {
  const raw = atob(b64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) {
    bytes[i] = raw.charCodeAt(i);
  }
  return new File([bytes], filename || "Document-Career-Copilot.pdf", {
    type: "application/pdf",
  });
}

function assignFilesToInput(target, files) {
  const dt = new DataTransfer();
  for (const file of files) {
    dt.items.add(file);
  }
  target.files = dt.files;
  target.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
  target.dispatchEvent(new Event("change", { bubbles: true, composed: true }));
}

function attachPdfFiles(cvPdfBase64, cvFilename, letterPdfBase64, letterFilename) {
  const fileInputs = queryAllDeep(document, 'input[type="file"]');
  const entries = fileInputs
    .map((inp) => ({
      inp,
      ownHint: collectHintTiers(inp).slice(0, 2).join(" ").toLowerCase(),
      hint: collectFileInputHint(inp),
      accept: String(inp.getAttribute("accept") || "").toLowerCase(),
    }))
    .filter(({ inp, hint }) => !isImageOnlyFileInput(inp, hint));

  let cvEntry = null;
  if (cvPdfBase64) {
    const cvPool = entries.filter(({ inp, hint }) => !isCoverLetterFileInput(inp, hint));
    cvEntry =
      cvPool.find(
        ({ hint }) => /(cv|resume|curriculum)/.test(hint) && !/(autofill|easy[-_ ]?apply|parse)/.test(hint),
      ) ||
      cvPool.find(({ hint }) => /(cv|resume|curriculum)/.test(hint)) ||
      cvPool.find(
        ({ hint, accept }) =>
          /(dropzone|fichier|file|upload|candidature|oneclick|document|pdf)/.test(hint) ||
          accept.includes("pdf"),
      ) ||
      cvPool[0] ||
      null;
  }

  let letterEntry = null;
  if (letterPdfBase64) {
    const distinctEntries = entries.filter((e) => !cvEntry || e.inp !== cvEntry.inp);
    letterEntry =
      distinctEntries.find(({ inp, hint }) => isCoverLetterFileInput(inp, hint)) ||
      distinctEntries.find(({ ownHint, hint }) => /(cover[-_ ]?letter|lettre|motivation)/.test(`${ownHint} ${hint}`)) ||
      null;
    // Only share the CV file input if it explicitly accepts multiple files
    if (!letterEntry && cvEntry && cvEntry.inp.multiple) {
      letterEntry = cvEntry;
    }
  }

  let attachedCv = false;
  let attachedLetter = false;
  if (cvEntry && letterEntry && cvEntry.inp === letterEntry.inp && cvEntry.inp.multiple) {
    assignFilesToInput(cvEntry.inp, [
      base64ToPdfFile(cvPdfBase64, cvFilename || "CV-Career-Copilot.pdf"),
      base64ToPdfFile(letterPdfBase64, letterFilename || "Lettre-Career-Copilot.pdf"),
    ]);
    attachedCv = true;
    attachedLetter = true;
  } else {
    if (cvEntry && cvPdfBase64) {
      assignFilesToInput(cvEntry.inp, [
        base64ToPdfFile(cvPdfBase64, cvFilename || "CV-Career-Copilot.pdf"),
      ]);
      attachedCv = true;
    }
    if (letterEntry && letterPdfBase64) {
      assignFilesToInput(letterEntry.inp, [
        base64ToPdfFile(letterPdfBase64, letterFilename || "Lettre-Career-Copilot.pdf"),
      ]);
      attachedLetter = true;
    }
  }

  return { attachedCv, attachedLetter };
}

function applyFieldHighlight(el, kind) {
  if (!el || !el.style) return;
  if (kind === "filled") {
    el.setAttribute("data-cc-state", "filled");
    el.removeAttribute("data-cc-missing");
    el.style.outline = "2px solid #15623d";
    el.style.outlineOffset = "1px";
  } else if (kind === "missing") {
    el.setAttribute("data-cc-state", "missing");
    el.setAttribute("data-cc-missing", "1");
    el.style.outline = "2px solid #c26a19";
    el.style.outlineOffset = "1px";
  }
}

function isControlRequired(el, tiers) {
  if (!el) return false;
  if (el.required || el.getAttribute("aria-required") === "true") return true;
  const near = tiers.slice(0, 2).join(" ");
  return /\*|\bobligatoire\b|\brequired\b/.test(near);
}

function isControlEmpty(el) {
  const tag = (el.tagName || "").toLowerCase();
  if (tag === "select") {
    return !String(el.value || "").trim();
  }
  const type = String(el.type || "text").toLowerCase();
  if (type === "checkbox" || type === "radio") return !el.checked;
  if (type === "file") return !(el.files && el.files.length > 0);
  return !String(el.value || "").trim();
}

function auditMissingRequiredFields() {
  const missingLabels = [];
  const controls = queryAllDeep(document, "input, textarea, select");
  for (const el of controls) {
    if (!el || el.disabled || el.readOnly || !isVisibleNode(el)) continue;
    const tag = el.tagName.toLowerCase();
    const type = String(el.type || "text").toLowerCase();
    if (
      tag === "input" &&
      ["hidden", "password", "submit", "button", "reset", "radio", "file", "image", "search"].includes(
        type,
      )
    ) {
      continue;
    }
    const tiers = collectHintTiers(el);
    if (!isControlRequired(el, tiers)) continue;
    if (!isControlEmpty(el)) {
      el.removeAttribute("data-cc-missing");
      continue;
    }
    applyFieldHighlight(el, "missing");
    const rawLabel = (
      (el.id &&
        el.getRootNode &&
        el.getRootNode().querySelector &&
        readElementTextDeep(el.getRootNode().querySelector(`label[for="${CSS.escape(el.id)}"]`))) ||
      el.getAttribute("aria-label") ||
      el.getAttribute("placeholder") ||
      tiers[0] ||
      "Champ obligatoire"
    )
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 48);
    if (rawLabel && !missingLabels.includes(rawLabel)) {
      missingLabels.push(rawLabel);
    }
  }
  return { count: missingLabels.length, labels: missingLabels.slice(0, 6) };
}

function focusNextMissingField() {
  const missing = queryAllDeep(document, '[data-cc-missing="1"]').find(
    (el) => isVisibleNode(el) && isControlEmpty(el),
  );
  if (!missing) return { ok: false, found: false };
  try {
    missing.scrollIntoView({ behavior: "smooth", block: "center" });
    missing.focus();
  } catch {
    // ignore focus errors on custom widgets
  }
  return { ok: true, found: true };
}

function fillAtsForm(payload) {
  const profile = (payload && payload.profile) || {};
  const letter = String((payload && payload.letter) || "");
  const filledFields = [];

  // Human-in-the-loop only: fills fields & attaches PDFs, NEVER clicks Submit/Send.
  const inputs = queryAllDeep(document, "input, textarea");
  let editableCount = 0;
  for (const el of inputs) {
    if (!isEditableInput(el)) continue;
    editableCount += 1;
    const tiers = collectHintTiers(el);
    const match = matchProfileField(el, tiers, profile, letter);
    if (!match || !match.value) continue;
    if (!String(el.value || "").trim()) {
      setNativeValue(el, String(match.value));
      applyFieldHighlight(el, "filled");
      filledFields.push(match.key);
    }
  }

  let attachedCv = false;
  let attachedLetter = false;
  if (payload && (payload.cvPdfBase64 || payload.letterPdfBase64)) {
    try {
      const pdfRes = attachPdfFiles(
        payload.cvPdfBase64 || "",
        payload.cvFilename || "",
        payload.letterPdfBase64 || "",
        payload.letterFilename || "",
      );
      attachedCv = pdfRes.attachedCv;
      attachedLetter = pdfRes.attachedLetter;
    } catch {
      attachedCv = false;
      attachedLetter = false;
    }
  }

  const missingRequired = auditMissingRequiredFields();

  return {
    ok: true,
    platform: detectPlatform(),
    scannedInputs: editableCount,
    profileConfigured: Boolean(profile.configured),
    filledCount: filledFields.length,
    filledFields: Array.from(new Set(filledFields)),
    attachedCv,
    attachedLetter,
    missingRequiredCount: missingRequired.count,
    missingRequiredLabels: missingRequired.labels,
    externalFormUrl: editableCount === 0 ? detectExternalFormIframe() : "",
  };
}

ext.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!sender || sender.id !== ext.runtime.id) return false;
  if (!msg || !msg.type) return false;
  // Avoid hidden/tracking/third-party subframes without editable or file inputs hijacking the response
  if (
    window !== window.top &&
    !queryAllDeep(document, "input, textarea").some(
      (el) => isEditableInput(el) || (el.tagName === "INPUT" && el.type === "file"),
    )
  ) {
    return false;
  }
  if (msg.type === "EXTRACT_OFFER") {
    sendResponse(extractOfferFromDom());
    return false;
  }
  if (msg.type === "FILL_FORM") {
    sendResponse(fillAtsForm(msg.payload));
    return false;
  }
  if (msg.type === "FOCUS_NEXT_MISSING") {
    sendResponse(focusNextMissingField());
    return false;
  }
  return false;
});
})();
