import { Component, useEffect, useRef, type ButtonHTMLAttributes, type ErrorInfo, type ReactNode } from "react";
import { AlertCircle, RefreshCw, X } from "lucide-react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
type ButtonSize = "sm" | "md";

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    "bg-editorial text-on-accent border border-editorial hover:opacity-90 disabled:opacity-50",
  secondary:
    "bg-surface text-ink border border-hairline hover:bg-subtle disabled:opacity-50",
  ghost:
    "bg-transparent text-ink-secondary border border-transparent hover:bg-subtle hover:text-ink disabled:opacity-50",
  danger:
    "bg-surface text-err border border-hairline hover:bg-subtle disabled:opacity-50",
};

const BUTTON_SIZES: Record<ButtonSize, string> = {
  sm: "px-2.5 py-1.5 text-xs",
  md: "px-3.5 py-2 text-sm",
};

export function Button({
  variant = "secondary",
  size = "md",
  className = "",
  type = "button",
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: ButtonSize;
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors cursor-pointer disabled:cursor-not-allowed ${BUTTON_VARIANTS[variant]} ${BUTTON_SIZES[size]} ${className}`}
      {...rest}
    />
  );
}

type BadgeTone = "neutral" | "accent" | "warm" | "ok" | "warn" | "err";

const BADGE_TONES: Record<BadgeTone, string> = {
  neutral: "bg-subtle text-ink-secondary border-hairline",
  accent: "bg-subtle text-editorial border-hairline",
  warm: "bg-subtle text-sienna border-hairline",
  ok: "bg-subtle text-ok border-hairline",
  warn: "bg-subtle text-warn border-hairline",
  err: "bg-subtle text-err border-hairline",
};

export function Badge({
  tone = "neutral",
  mono = false,
  children,
}: {
  tone?: BadgeTone;
  mono?: boolean;
  children: ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center rounded border px-2 py-0.5 text-xs font-medium ${BADGE_TONES[tone]} ${mono ? "font-mono tabular-nums" : ""}`}
    >
      {children}
    </span>
  );
}

const STATUS_LABELS: Record<string, { label: string; tone: BadgeTone }> = {
  new: { label: "Nouvelle", tone: "neutral" },
  shortlist: { label: "Retenue", tone: "accent" },
  prepared: { label: "Dossier prêt", tone: "ok" },
  applied: { label: "Envoyée", tone: "accent" },
  sent: { label: "Envoyée", tone: "accent" },
  to_finish: { label: "À finaliser", tone: "warn" },
  submission_pending: { label: "En cours", tone: "warn" },
  submission_unknown: { label: "À confirmer", tone: "warn" },
  replied: { label: "Réponse", tone: "ok" },
  interview: { label: "Entretien", tone: "ok" },
  rejected: { label: "Refusée", tone: "neutral" },
  ignored: { label: "Écartée", tone: "neutral" },
  withdrawn: { label: "Retirée", tone: "neutral" },
};

export function StatusBadge({ status }: { status: string }) {
  const spec = STATUS_LABELS[status] || { label: status || "n/c", tone: "neutral" as const };
  return <Badge tone={spec.tone}>{spec.label}</Badge>;
}

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 py-4" aria-busy="true" aria-label="Chargement en cours">
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="h-14 w-full animate-pulse rounded-md border border-hairline bg-subtle/70"
        />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="rounded-md border border-hairline bg-surface px-6 py-10 text-center">
      <p className="font-editorial text-xl text-ink">{title}</p>
      <p className="mx-auto mt-1.5 max-w-md text-sm text-ink-secondary">{description}</p>
      {action ? <div className="mt-5 flex justify-center">{action}</div> : null}
    </div>
  );
}

export function ErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-err/40 bg-surface px-4 py-3 text-sm text-err"
    >
      <div className="flex items-center gap-2">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          <RefreshCw className="h-3.5 w-3.5" />
          Réessayer
        </Button>
      ) : null}
    </div>
  );
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function useFocusTrap(
  active: boolean,
  containerRef: React.RefObject<HTMLElement | null>,
  onEscape: () => void,
) {
  const onEscapeRef = useRef(onEscape);
  onEscapeRef.current = onEscape;

  useEffect(() => {
    if (!active) return;
    const prevFocused = document.activeElement as HTMLElement | null;
    const el = containerRef.current;
    const focusables = el ? Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)) : [];
    focusables[0]?.focus();
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape") {
        onEscapeRef.current();
        return;
      }
      if (ev.key !== "Tab" || !el) return;
      const items = Array.from(el.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
      if (items.length === 0) return;
      const first = items[0];
      const last = items[items.length - 1];
      if (ev.shiftKey && document.activeElement === first) {
        ev.preventDefault();
        last.focus();
      } else if (!ev.shiftKey && document.activeElement === last) {
        ev.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("keydown", onKey);
      prevFocused?.focus?.();
    };
  }, [active, containerRef]);
}

export class ErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };

  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }

  componentDidCatch(_error: Error, _info: ErrorInfo): void {
    // Error handled gracefully by reload fallback UI
  }

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="rounded-md border border-err/40 bg-surface p-6 text-center space-y-3"
        >
          <p className="font-editorial text-lg font-medium text-ink">
            L&apos;interface vient peut-être d&apos;être mise à jour
          </p>
          <p className="text-sm text-ink-secondary">
            Recharge la page pour charger la dernière version de cette vue.
          </p>
          <Button variant="primary" size="sm" onClick={() => window.location.reload()}>
            <RefreshCw className="h-3.5 w-3.5" />
            Recharger la page
          </Button>
        </div>
      );
    }
    return this.props.children;
  }
}

export function ModalShell({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const dialogRef = useRef<HTMLDivElement>(null);
  useFocusTrap(open, dialogRef, onClose);

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      role="dialog"
      aria-modal="true"
      aria-label={title}
    >
      <div
        ref={dialogRef}
        className="w-full max-w-lg rounded-md border border-hairline bg-surface p-5 shadow-lg"
      >
        <div className="mb-4 flex items-center justify-between border-b border-hairline pb-3">
          <h2 className="font-editorial text-xl font-medium text-ink">{title}</h2>
          <Button variant="ghost" size="sm" onClick={onClose} aria-label="Fermer">
            <X className="h-4 w-4" />
          </Button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ConfirmModal({
  open,
  title,
  message,
  confirmLabel = "Confirmer",
  cancelLabel = "Annuler",
  danger = false,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel?: string;
  cancelLabel?: string;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <ModalShell open={open} title={title} onClose={onCancel}>
      <p className="text-sm leading-relaxed text-ink-secondary">{message}</p>
      <div className="mt-5 flex justify-end gap-2">
        <Button type="button" variant="secondary" size="sm" onClick={onCancel}>
          {cancelLabel}
        </Button>
        <Button
          type="button"
          variant={danger ? "danger" : "primary"}
          size="sm"
          onClick={onConfirm}
        >
          {confirmLabel}
        </Button>
      </div>
    </ModalShell>
  );
}
