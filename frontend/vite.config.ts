import { mkdirSync, renameSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

function moveIndexHtmlToTemplates(): Plugin {
  return {
    name: "move-index-html-to-templates",
    closeBundle() {
      const staticDir = resolve(import.meta.dirname, "../src/career_copilot/web/static");
      const templatesDir = resolve(import.meta.dirname, "../src/career_copilot/web/templates");
      const builtHtml = resolve(staticDir, "index.html");
      const targetHtml = resolve(templatesDir, "index.html");
      if (existsSync(builtHtml)) {
        mkdirSync(templatesDir, { recursive: true });
        renameSync(builtHtml, targetHtml);
      }
    },
  };
}

function stripManifestForDemo(): Plugin {
  return {
    name: "strip-manifest-for-demo",
    transformIndexHtml(html) {
      return html.replace(/^[ \t]*<link\s+rel="manifest"\s+href="\/manifest\.webmanifest"\s*\/?>\r?\n?/m, "");
    },
  };
}

const isDemoStatic = process.env.VITE_DEMO_STATIC === "1";

export default defineConfig({
  base: isDemoStatic ? "/career-copilot-fr/" : "/static/",
  plugins: isDemoStatic
    ? [react(), tailwindcss(), stripManifestForDemo()]
    : [react(), tailwindcss(), moveIndexHtmlToTemplates()],
  build: {
    outDir: isDemoStatic ? "dist-demo" : "../src/career_copilot/web/static",
    emptyOutDir: true,
    assetsDir: "assets",
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8765",
      "/healthz": "http://127.0.0.1:8765",
    },
  },
});
