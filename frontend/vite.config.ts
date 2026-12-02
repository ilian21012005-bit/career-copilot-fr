import { mkdirSync, renameSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

function moveIndexHtmlToTemplates(): Plugin {
  return {
    name: "move-index-html-to-templates",
    closeBundle() {
      const staticDir = resolve(__dirname, "../src/career_copilot/web/static");
      const templatesDir = resolve(__dirname, "../src/career_copilot/web/templates");
      const builtHtml = resolve(staticDir, "index.html");
      const targetHtml = resolve(templatesDir, "index.html");
      if (existsSync(builtHtml)) {
        mkdirSync(templatesDir, { recursive: true });
        renameSync(builtHtml, targetHtml);
      }
    },
  };
}

export default defineConfig({
  base: "/static/",
  plugins: [react(), tailwindcss(), moveIndexHtmlToTemplates()],
  build: {
    outDir: "../src/career_copilot/web/static",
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
