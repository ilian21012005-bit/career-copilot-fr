import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import test from "node:test";
import vm from "node:vm";

const EXT_DIR = resolve(process.cwd(), "extension");

function extractRegex(source, constName) {
  const match = source.match(new RegExp(`const ${constName}\\s*=\\s*([\\s\\S]*?);`));
  assert.ok(match, `Const ${constName} introuvable`);
  return vm.runInNewContext(match[1]);
}

function extractFunction(source, fnName) {
  const start = source.indexOf(`function ${fnName}(`);
  assert.ok(start >= 0, `Fonction ${fnName} introuvable`);
  let depth = 0;
  let end = -1;
  for (let i = source.indexOf("{", start); i < source.length; i += 1) {
    if (source[i] === "{") depth += 1;
    else if (source[i] === "}") {
      depth -= 1;
      if (depth === 0) {
        end = i + 1;
        break;
      }
    }
  }
  assert.ok(end > start, `Fin de ${fnName} introuvable`);
  return source.slice(start, end);
}

test("IFRAME_CAREER_HOST_RE allows known ATS hosts and blocks spoofed subdomains", () => {
  const src = readFileSync(resolve(EXT_DIR, "content.js"), "utf8");
  const re = extractRegex(src, "IFRAME_CAREER_HOST_RE");

  for (const okHost of [
    "boards.greenhouse.io",
    "job-boards.eu.greenhouse.io",
    "jobs.lever.co",
    "jobs.ashbyhq.com",
    "jobs.smartrecruiters.com",
    "acme.teamtailor.com",
    "acme.recruitee.com",
    "acme.myworkdayjobs.com",
    "www.welcometothejungle.com",
  ]) {
    assert.equal(re.test(okHost), true, `Doit accepter ${okHost}`);
  }

  for (const badHost of [
    "jobs.evil.com",
    "apply.attacker.tld",
    "careers.phishing.org",
    "evil-greenhouse.io",
    "greenhouse.io.evil.com",
    "www.google.com",
  ]) {
    assert.equal(re.test(badHost), false, `Doit rejeter ${badHost}`);
  }
});

test("isLoopbackOrigin strictly accepts only loopback HTTP origins", () => {
  const src = readFileSync(resolve(EXT_DIR, "background.js"), "utf8");
  const fnSrc = extractFunction(src, "isLoopbackOrigin");
  const isLoopbackOrigin = vm.runInNewContext(`(${fnSrc})`, { URL });

  assert.equal(isLoopbackOrigin("http://127.0.0.1:8765"), true);
  assert.equal(isLoopbackOrigin("http://localhost:8766"), true);
  assert.equal(isLoopbackOrigin("http://[::1]:8765"), true);

  assert.equal(isLoopbackOrigin("https://127.0.0.1:8765"), false);
  assert.equal(isLoopbackOrigin("http://127.0.0.1.evil.com:8765"), false);
  assert.equal(isLoopbackOrigin("http://user:pass@127.0.0.1:8765"), false);
  assert.equal(isLoopbackOrigin("http://127.0.0.1:8765/api"), false);
  assert.equal(isLoopbackOrigin("http://192.168.1.10:8765"), false);
});

test("sanitizePdfFilename & filenameFromDisposition prevent traversal and CRLF", () => {
  const src = readFileSync(resolve(EXT_DIR, "background.js"), "utf8");
  const ctx = { decodeURIComponent };
  vm.runInNewContext(
    `${extractFunction(src, "sanitizePdfFilename")}\n${extractFunction(src, "filenameFromDisposition")}`,
    ctx,
  );

  assert.equal(ctx.sanitizePdfFilename("../../etc/passwd", "CV.pdf"), "passwd.pdf");
  assert.equal(ctx.sanitizePdfFilename("Lettre-Alex-Alan.pdf", "fallback.pdf"), "Lettre-Alex-Alan.pdf");
  assert.equal(
    ctx.filenameFromDisposition('attachment; filename="Lettre-Alex-Mirakl.pdf"', "fallback.pdf"),
    "Lettre-Alex-Mirakl.pdf",
  );
  assert.equal(
    ctx.filenameFromDisposition("attachment; filename*=UTF-8''CV-Alex%20Martin.pdf", "fallback.pdf"),
    "CV-Alex-Martin.pdf",
  );
  assert.equal(ctx.filenameFromDisposition("", "fallback.pdf"), "fallback.pdf");
});

test("extractJsonLdJobPosting parses schema.org JobPosting from generic career pages", () => {
  const src = readFileSync(resolve(EXT_DIR, "content.js"), "utf8");
  const cleanTextFn = extractFunction(src, "cleanText");
  const ldFn = extractFunction(src, "extractJsonLdJobPosting");
  const jsonLd = JSON.stringify({
    "@context": "https://schema.org",
    "@type": "JobPosting",
    title: "Stage Juriste Droit Social (H/F)",
    hiringOrganization: { "@type": "Organization", name: "Cabinet Brestois" },
    jobLocation: {
      "@type": "Place",
      address: { "@type": "PostalAddress", addressLocality: "Brest" },
    },
    description: "<p>Stage de 4 mois en droit du travail.</p>",
  });
  const ctx = {
    document: {
      querySelectorAll: () => [{ textContent: jsonLd }],
    },
  };
  vm.runInNewContext(`${cleanTextFn}\n${ldFn}`, ctx);
  const res = ctx.extractJsonLdJobPosting();
  assert.equal(res.title, "Stage Juriste Droit Social (H/F)");
  assert.equal(res.company, "Cabinet Brestois");
  assert.equal(res.city, "Brest");
  assert.match(res.text, /Stage de 4 mois en droit du travail/);
});

test("popup.js and background.js enforce explicit frameId targeting and 2000-char URLs", () => {
  const popupSrc = readFileSync(resolve(EXT_DIR, "popup.js"), "utf8");
  const bgSrc = readFileSync(resolve(EXT_DIR, "background.js"), "utf8");
  assert.ok(popupSrc.includes("detectLoadedAtsFrame"), "detectLoadedAtsFrame manquant");
  assert.ok(popupSrc.includes("{ frameId: targetFrameId }"), "targetFrameId manquant dans popup.js");
  assert.ok(bgSrc.includes("{ frameId: targetFrameId }"), "targetFrameId manquant dans background.js");
  assert.ok(!bgSrc.includes("rawUrl.slice(0, 500)"), "Troncature 500 car. encore présente");
});

test("popup.js and background.js support named multi-CV selection by cv_id", () => {
  const popupSrc = readFileSync(resolve(EXT_DIR, "popup.js"), "utf8");
  const bgSrc = readFileSync(resolve(EXT_DIR, "background.js"), "utf8");
  assert.ok(popupSrc.includes("preferredCvId"), "preferredCvId manquant dans popup.js");
  assert.ok(popupSrc.includes("optgroup"), "optgroup par catégorie manquant dans popup.js");
  assert.ok(bgSrc.includes("/api/v1/cvs/item/"), "endpoint item CV manquant dans background.js");
  assert.ok(bgSrc.includes("?cv_id="), "query param cv_id manquant dans background.js");
});
