import { useEffect, useRef, useState } from "react";
import { X } from "lucide-react";
import { api } from "../lib/api";
import type { CitySuggestion, SetupZone } from "../lib/types";

export function ZonePickerField({
  inputId,
  label,
  placeholder,
  zones,
  defaultKm,
  inputBgClass = "bg-canvas",
  chipBgClass = "bg-subtle",
  onChangeZones,
}: {
  inputId: string;
  label: string;
  placeholder: string;
  zones: SetupZone[];
  defaultKm: number;
  inputBgClass?: string;
  chipBgClass?: string;
  onChangeZones: (zones: SetupZone[]) => void;
}) {
  const [cityInput, setCityInput] = useState("");
  const [cityHits, setCityHits] = useState<CitySuggestion[]>([]);
  const [hitIdx, setHitIdx] = useState(-1);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (cityHits.length === 0) return;
    const onDocDown = (ev: MouseEvent) => {
      if (boxRef.current && !boxRef.current.contains(ev.target as Node)) {
        setCityHits([]);
      }
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [cityHits.length]);

  const handleCityQuery = async (val: string) => {
    setCityInput(val);
    setHitIdx(-1);
    if (val.trim().length < 2) {
      setCityHits([]);
      return;
    }
    try {
      const res = await api.searchCities(val.trim());
      setCityHits(res.items);
    } catch {
      setCityHits([]);
    }
  };

  const addZone = (city: CitySuggestion) => {
    if (!zones.some((z) => z.name.toLowerCase() === city.name.toLowerCase())) {
      onChangeZones([
        ...zones,
        {
          name: city.name,
          lat: city.lat,
          lon: city.lon,
          km: Math.max(1, Math.min(150, defaultKm || 30)),
          department: city.department,
          insee: city.insee,
        },
      ]);
    }
    setCityInput("");
    setCityHits([]);
    setHitIdx(-1);
  };

  return (
    <div className="space-y-2">
      <label htmlFor={inputId} className="block text-xs font-medium text-ink-secondary">
        {label}
      </label>
      {zones.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {zones.map((z) => (
            <span
              key={z.name}
              className={`inline-flex items-center gap-1.5 rounded border border-hairline ${chipBgClass} px-2.5 py-1 text-xs text-ink`}
            >
              <span>{z.name}</span>
              <input
                type="number"
                min={1}
                max={150}
                value={z.km}
                aria-label={`Rayon km pour ${z.name}`}
                onChange={(e) => {
                  const kmVal = Math.max(1, Math.min(150, Number(e.target.value) || 1));
                  onChangeZones(
                    zones.map((item) => (item.name === z.name ? { ...item, km: kmVal } : item)),
                  );
                }}
                className="w-12 rounded border border-hairline bg-surface px-1 py-0.5 text-center font-mono text-[11px] text-ink"
              />
              <span className="text-[11px] text-ink-muted">km</span>
              <button
                type="button"
                aria-label={`Retirer ${z.name}`}
                onClick={() => onChangeZones(zones.filter((item) => item.name !== z.name))}
                className="text-ink-muted hover:text-err cursor-pointer"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
      <div ref={boxRef} className="relative">
        <input
          id={inputId}
          type="text"
          value={cityInput}
          onChange={(e) => void handleCityQuery(e.target.value)}
          onKeyDown={(e) => {
            if (cityHits.length === 0) return;
            if (e.key === "ArrowDown") {
              e.preventDefault();
              setHitIdx((i) => Math.min(cityHits.length - 1, i + 1));
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              setHitIdx((i) => Math.max(0, i - 1));
            } else if (e.key === "Enter" && hitIdx >= 0 && cityHits[hitIdx]) {
              e.preventDefault();
              addZone(cityHits[hitIdx]);
            } else if (e.key === "Escape") {
              setCityHits([]);
            }
          }}
          placeholder={placeholder}
          className={`w-full rounded-md border border-hairline ${inputBgClass} px-3 py-1.5 text-sm text-ink`}
        />
        {cityHits.length > 0 ? (
          <ul
            role="listbox"
            className="absolute z-20 mt-1 max-h-44 w-full overflow-y-auto rounded-md border border-hairline bg-surface shadow-md"
          >
            {cityHits.map((c, idx) => (
              <li key={`${c.insee}-${c.postal_code}`}>
                <button
                  type="button"
                  onClick={() => addZone(c)}
                  className={`w-full px-3 py-1.5 text-left text-xs cursor-pointer ${
                    idx === hitIdx ? "bg-subtle font-medium text-editorial" : "hover:bg-subtle"
                  }`}
                >
                  {c.label}
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
    </div>
  );
}
