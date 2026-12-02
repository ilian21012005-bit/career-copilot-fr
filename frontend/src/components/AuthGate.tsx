import { useState, type FormEvent } from "react";
import { KeyRound, ShieldCheck, Terminal } from "lucide-react";
import { Button, ErrorBanner } from "./UiPrimitives";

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
          Authentification locale requise
        </div>
        <h1 className="mt-2 font-editorial text-3xl font-medium text-ink">Career Copilot FR</h1>
        <p className="mt-2 text-sm leading-relaxed text-ink-secondary">
          Tes données personnelles, ton profil et tes candidatures restent strictement en local sur{" "}
          <span className="font-mono">127.0.0.1</span>. Utilise la commande ci-dessous pour ouvrir
          une session automatiquement ou colle ton jeton d&apos;accès local.
        </p>

        <div className="mt-4 rounded-md border border-hairline bg-subtle px-3.5 py-2.5 font-mono text-xs text-ink">
          <div className="flex items-center gap-2 text-ink-muted">
            <Terminal className="h-3.5 w-3.5" />
            <span>Amorçage navigateur en 1 clic</span>
          </div>
          <p className="mt-1">career-copilot serve --open</p>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-3">
          {error ? <ErrorBanner message={error} /> : null}
          <div>
            <label htmlFor="cc-token" className="block text-sm font-medium text-ink">
              Jeton Bearer local
            </label>
            <input
              id="cc-token"
              type="password"
              value={tokenInput}
              onChange={(e) => setTokenInput(e.target.value)}
              placeholder="Colle ton jeton (≥ 32 caractères)"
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
