import { useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "../lib/api";
import type { RomeSuggestion } from "../lib/types";
import { Button } from "./UiPrimitives";

export function RomeTitlePicker({
  inputId,
  label,
  placeholder,
  titles,
  onChangeTitles,
}: {
  inputId: string;
  label: string;
  placeholder?: string;
  titles: string[];
  onChangeTitles: (next: string[]) => void;
}) {
  const [draft, setDraft] = useState("");
  const [suggestions, setSuggestions] = useState<RomeSuggestion[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const q = draft.trim();
    if (q.length < 2) {
      setSuggestions([]);
      setOpen(false);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void api
        .searchRome(q)
        .then((res) => {
          if (!cancelled) {
            setSuggestions(res.items);
            setOpen(res.items.length > 0);
          }
        })
        .catch(() => {
          if (!cancelled) setSuggestions([]);
        });
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [draft]);

  const addValues = (values: string[]) => {
    const lowerSet = new Set(titles.map((t) => t.toLowerCase()));
    const fresh = values
      .map((s) => s.trim())
      .filter((s) => s && !lowerSet.has(s.toLowerCase()));
    if (fresh.length === 0) return;
    onChangeTitles([...titles, ...fresh].slice(0, 40));
    setDraft("");
    setSuggestions([]);
    setOpen(false);
  };

  const addDraft = () => addValues(draft.split(","));

  return (
    <div className="space-y-1.5">
      <label htmlFor={inputId} className="block text-xs font-medium text-ink-secondary">
        {label}
      </label>
      <div className="relative flex gap-1.5">
        <input
          id={inputId}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onFocus={() => suggestions.length > 0 && setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 160)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addDraft();
            }
          }}
          placeholder={
            placeholder ||
            "Tape un métier (ex : juriste, infirmier, réceptionniste, architecte…) — ROME 4.0"
          }
          className="flex-1 rounded border border-hairline bg-canvas px-2.5 py-1.5 text-xs text-ink"
        />
        <Button type="button" variant="secondary" size="sm" onClick={addDraft} aria-label="Ajouter métier">
          <Plus className="h-3.5 w-3.5" />
        </Button>

        {open && suggestions.length > 0 ? (
          <div className="absolute left-0 right-10 top-full z-20 mt-1 max-h-56 overflow-y-auto rounded-md border border-hairline bg-surface shadow-md">
            {suggestions.map((item) => (
              <button
                key={`${item.code_rome}-${item.label}`}
                type="button"
                onMouseDown={(e) => {
                  e.preventDefault();
                  addValues([item.title]);
                }}
                className="flex w-full items-center justify-between gap-2 border-b border-hairline/60 px-3 py-2 text-left text-xs text-ink last:border-b-0 hover:bg-canvas cursor-pointer"
              >
                <span className="min-w-0 truncate">
                  <span className="font-medium">{item.title}</span>
                  {item.domain ? (
                    <span className="ml-1.5 text-[11px] text-ink-muted">· {item.domain}</span>
                  ) : null}
                </span>
                <span className="shrink-0 rounded border border-hairline bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-ink-secondary">
                  {item.code_rome}
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {titles.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {titles.map((kw) => (
            <span
              key={kw}
              className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-0.5 text-xs text-ink"
            >
              {kw}
              <button
                type="button"
                aria-label={`Retirer ${kw}`}
                onClick={() => onChangeTitles(titles.filter((x) => x !== kw))}
                className="text-ink-muted hover:text-err cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
    </div>
  );
}
