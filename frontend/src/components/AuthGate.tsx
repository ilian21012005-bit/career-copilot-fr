import { useState, type FormEvent } from "react";
import { KeyRound, ShieldCheck, Terminal } from "lucide-react";
import { Button, ErrorBanner } from "./UiPrimitives";

function defaultTokenPathHint(): string {
  const ua = typeof navigator !== "undefined" ? navigator.userAgent : "";
  if (/Windows/i.test(ua)) return "%LOCALAPPDATA%\\career-copilot-fr\\career-copilot-token";
  if (/Macintosh|Mac OS/i.test(ua)) {
    return "~/Library/Application Support/career-copilot-fr/career-copilot-token";
  }
  return "~/.local/share/career-copilot-fr/career-copilot-token";
}

export function AuthGate({
  onSubmitToken,
  busy,
  error,
}: {
  onSubmitToken: (token: string) => Promise<void>;
  busy: boolean;
  error: string;
}) {
  const [tokenInput, setTokenInput] = useState("");
  const tokenHint = defaultTokenPathHint();

  const handleSubmit = (ev: FormEvent) => {
    ev.preventDefault();
    if (!tokenInput.trim() || busy) return;
    void onSubmitToken(tokenInput.trim());
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-canvas px-4 py-10">
      <section className="w-full max-w-lg rounded-md border border-hairline bg-surface p-7 shadow-sm">
        <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-wider text-editorial">
          <ShieldCheck className="h-4 w-4" />
          Espace local sécurisé
        </div>
        <h1 className="mt-2 font-editorial text-3xl font-medium text-ink">Career Copilot FR</h1>
        <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
          Tes CV, ton profil et tes candidatures restent strictement sur ton ordinateur. Lance la
          commande ci-dessous pour ouvrir ta session automatiquement, ou colle ta clé d&apos;accès
          locale.
        </p>

        <div className="mt-4 rounded-md border border-hairline bg-subtle px-3.5 py-2.5 font-mono text-xs text-ink space-y-1.5">
          <div className="flex items-center gap-2 text-ink-muted">
            <Terminal className="h-3.5 w-3.5" />
            <span>Ouvrir automatiquement en local</span>
          </div>
          <p>career-copilot start</p>
          <p className="font-sans text-[11px] text-ink-muted">
            Ou copie ta clé stockée localement dans{" "}
            <code className="font-mono">{tokenHint}</code>{" "}
            (Docker :{" "}
            <code className="font-mono">docker compose exec career-copilot cat /data/career-copilot-token</code>
            ).
          </p>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-3">
          {error ? <ErrorBanner message={error} /> : null}
          <div>
            <label htmlFor="cc-token" className="block text-sm font-medium text-ink">
              Clé d&apos;accès locale
            </label>
            <input
              id="cc-token"
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Colle ta clé d'accès locale"
              autoComplete="off"
              className="mt-1.5 w-full rounded-md border border-hairline bg-canvas px-3 py-2 font-mono text-sm text-ink placeholder:text-ink-muted"
            />
          </div>
          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={busy || tokenInput.trim().length < 8}
          >
            <KeyRound className="h-4 w-4" />
            {busy ? "Vérification…" : "Déverrouiller l'espace local"}
          </Button>
        </form>
      </section>
    </main>
  );
}
