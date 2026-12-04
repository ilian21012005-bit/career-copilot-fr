import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "./index.css";
import { App } from "./App";

if ("serviceWorker" in navigator && import.meta.env.VITE_DEMO_STATIC !== "1") {
  void navigator.serviceWorker.register("/sw.js").catch(() => {
    // non-fatal when running under restricted headless contexts
  });
}

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
}
