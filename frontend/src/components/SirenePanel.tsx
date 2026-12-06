import { useEffect, useRef, useState, type FormEvent } from "react";
import { Building2, Copy, ExternalLink, FilePlus2 } from "lucide-react";
import { api } from "../lib/api";
import type { CitySuggestion, SpontaneousCompany } from "../lib/types";
import { buildSpontaneousContactScript, PRESET_PROSPECT_DEFAULTS } from "./offerFormat";
import { Badge, Button, EmptyState, ErrorBanner } from "./UiPrimitives";

export function SirenePanel({
  defaultCity = "Paris",
  defaultContract = "stage",
  defaultPreset = "it_infra_cyber",
  onCreatedOffer,
  notify,
}: {
  defaultCity?: string;
  defaultContract?: string;
  defaultPreset?: string;
  onCreatedOffer?: (offerId: string) => void;
  notify?: (text: string, tone?: "info" | "success" | "error") => void;
}) {
  const presetSpec =
    PRESET_PROSPECT_DEFAULTS[defaultPreset] || PRESET_PROSPECT_DEFAULTS.it_infra_cyber;
  const [query, setQuery] = useState(presetSpec.initial);
  const [queryTouched, setQueryTouched] = useState(false);
  const [city, setCity] = useState(defaultCity);
  const [cityTouched, setCityTouched] = useState(false);
  const [targetContract, setTargetContract] = useState(defaultContract);
  const [contractTouched, setContractTouched] = useState(false);
  const [searchedContract, setSearchedContract] = useState(defaultContract);
  const [pmeOnly, setPmeOnly] = useState(defaultContract === "alternance");
  const [includeEi, setIncludeEi] = useState(false);
  const [degreeLevel, setDegreeLevel] = useState<"bac3_5" | "bac2" | "cap_bac">("bac3_5");
  const [creatingKey, setCreatingKey] = useState("");
  const [suggestions, setSuggestions] = useState<CitySuggestion[]>([]);
  const [cityActiveIdx, setCityActiveIdx] = useState(-1);
  const cityBoxRef = useRef<HTMLDivElement>(null);
  const [companies, setCompanies] = useState<SpontaneousCompany[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!queryTouched) {
      const next =
        PRESET_PROSPECT_DEFAULTS[defaultPreset] || PRESET_PROSPECT_DEFAULTS.it_infra_cyber;
      setQuery(next.initial);
    }
  }, [defaultPreset, queryTouched]);

  useEffect(() => {
    if (!cityTouched && defaultCity) {
      setCity(defaultCity);
    }
  }, [defaultCity, cityTouched]);

  useEffect(() => {
    if (!contractTouched) {
      setTargetContract(defaultContract);
      setPmeOnly(defaultContract === "alternance");
    }
  }, [defaultContract, contractTouched]);

  useEffect(() => {
    if (suggestions.length === 0) return;
    const onDocDown = (ev: MouseEvent) => {
      if (cityBoxRef.current && !cityBoxRef.current.contains(ev.target as Node)) {
        setSuggestions([]);
      }
    };
    document.addEventListener("mousedown", onDocDown);
    return () => document.removeEventListener("mousedown", onDocDown);
  }, [suggestions.length]);

  const handleCreateSpontaneous = async (c: SpontaneousCompany) => {
    const key = `${c.source}-${c.siret || c.name}`;
    setCreatingKey(key);
    try {
      const focus = query.trim() || c.naf || "Équipe";
      const title =
        targetContract === "alternance"
          ? `Candidature spontanée (Alternance) — ${focus}`
          : targetContract === "job_etudiant"
            ? `Candidature spontanée (Job étudiant) — ${focus}`
            : `Candidature spontanée (Stage) — ${focus}`;
      const res = await api.importOffer({
        title,
        company: c.name,
        city: c.city || city.trim(),
        contract: targetContract,
        text: [
          `Candidature spontanée ciblée auprès de ${c.name} (${c.city}${c.department ? ` - ${c.department}` : ""}).`,
          targetContract === "job_etudiant"
            ? "Disponibilité temps partiel étudiant (soirs, week-ends, vacances)."
            : "",
          c.naf ? `Code NAF : ${c.naf}.` : "",
          c.employees_label ? `Effectif : ${c.employees_label}.` : "",
          targetContract === "alternance" ? c.alternance_pitch || "" : "",
          c.attribution || "",
        ]
          .filter(Boolean)
          .join("\n"),
        fetch_remote: false,
      });
      const newId = String(res.offer?.id || "");
      notify?.(`Candidature spontanée créée pour ${c.name}.`, "success");
      if (newId) onCreatedOffer?.(newId);
    } catch (err) {
      notify?.(
        err instanceof Error ? err.message : "Impossible de créer la candidature spontanée.",
        "error",
      );
    } finally {
      setCreatingKey("");
    }
  };

  const handleCopyScript = async (c: SpontaneousCompany) => {
    const text =
      c.contact_script && targetContract === searchedContract
        ? c.contact_script
        : buildSpontaneousContactScript(c, targetContract);
    try {
      await navigator.clipboard.writeText(text);
      notify?.(`Script d'accroche copié pour ${c.name}.`, "success");
    } catch {
      notify?.("Copie impossible sur ce navigateur.", "error");
    }
  };

  const handleCityInput = async (val: string) => {
    setCityTouched(true);
    setCity(val);
    setCityActiveIdx(-1);
    if (val.trim().length < 2) {
      setSuggestions([]);
      return;
    }
    try {
      const res = await api.searchCities(val.trim());
      setSuggestions(res.items);
    } catch {
      setSuggestions([]);
    }
  };

  const runSearch = async (overrideQuery?: string) => {
    const effectiveQuery = (overrideQuery ?? query).trim();
    setLoading(true);
    setError("");
    setSuggestions([]);
    try {
      const res = await api.searchSpontaneous({
        query: effectiveQuery,
        city: city.trim(),
        include_lba: targetContract === "alternance",
        pme_only: pmeOnly,
        include_employing_ei: includeEi,
        degree_level: degreeLevel,
        contract: targetContract as "stage" | "alternance" | "job_etudiant",
        limit: 15,
      });
      setCompanies(res.items);
      setSearchedContract(targetContract);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur lors de la recherche d'entreprises.");
    } finally {
      setLoading(false);
    }
  };

  const handleSearch = (ev: FormEvent) => {
    ev.preventDefault();
    void runSearch();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium text-ink-secondary">Recherches rapides :</span>
        {presetSpec.chips.map((preset) => (
          <Button
            key={preset.query}
            variant="secondary"
            size="sm"
            onClick={() => {
              setQueryTouched(true);
              setQuery(preset.query);
              void runSearch(preset.query);
            }}
          >
            {preset.label}
          </Button>
        ))}
      </div>

      <form
        onSubmit={handleSearch}
        className="space-y-3 rounded-md border border-hairline bg-surface p-4"
      >
        <div className="grid items-end gap-3 sm:grid-cols-4">
          <div>
            <label htmlFor="sirene-q" className="block text-xs font-medium text-ink-secondary">
              Activité ou mot-clé
            </label>
            <input
              id="sirene-q"
              type="text"
              value={query}
              onChange={(e) => {
                setQueryTouched(true);
                setQuery(e.target.value);
              }}
              placeholder="ex : cabinet avocat, pharmacie, hôtel, informatique"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
          </div>
          <div ref={cityBoxRef} className="relative">
            <label htmlFor="sirene-city" className="block text-xs font-medium text-ink-secondary">
              Ville (France)
            </label>
            <input
              id="sirene-city"
              type="text"
              value={city}
              onChange={(e) => void handleCityInput(e.target.value)}
              onKeyDown={(e) => {
                if (suggestions.length === 0) return;
                if (e.key === "ArrowDown") {
                  e.preventDefault();
                  setCityActiveIdx((i) => Math.min(suggestions.length - 1, i + 1));
                } else if (e.key === "ArrowUp") {
                  e.preventDefault();
                  setCityActiveIdx((i) => Math.max(0, i - 1));
                } else if (e.key === "Enter" && cityActiveIdx >= 0 && suggestions[cityActiveIdx]) {
                  e.preventDefault();
                  setCityTouched(true);
                  setCity(suggestions[cityActiveIdx].name);
                  setSuggestions([]);
                } else if (e.key === "Escape") {
                  setSuggestions([]);
                }
              }}
              placeholder="ex : Lyon, Nantes, 69100"
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            />
            {suggestions.length > 0 ? (
              <ul
                role="listbox"
                className="absolute z-20 mt-1 max-h-48 w-full overflow-y-auto rounded-md border border-hairline bg-surface shadow-md"
              >
                {suggestions.map((c, idx) => (
                  <li key={`${c.insee}-${c.postal_code}`}>
                    <button
                      type="button"
                      onClick={() => {
                        setCityTouched(true);
                        setCity(c.name);
                        setSuggestions([]);
                      }}
                      className={`w-full px-3 py-1.5 text-left text-xs cursor-pointer ${
                        idx === cityActiveIdx ? "bg-subtle font-medium text-editorial" : "hover:bg-subtle"
                      }`}
                    >
                      {c.label}
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
          <div>
            <label htmlFor="sirene-contract" className="block text-xs font-medium text-ink-secondary">
              Contrat visé
            </label>
            <select
              id="sirene-contract"
              value={targetContract}
              onChange={(e) => {
                const next = e.target.value;
                setContractTouched(true);
                setTargetContract(next);
                setPmeOnly(next === "alternance");
              }}
              className="mt-1 w-full rounded-md border border-hairline bg-canvas px-3 py-1.5 text-sm text-ink"
            >
              <option value="stage">Stage</option>
              <option value="alternance">Alternance</option>
              <option value="job_etudiant">Job étudiant</option>
            </select>
          </div>
          <div className="flex items-end">
            <Button type="submit" variant="primary" className="w-full" disabled={loading}>
              <Building2 className="h-4 w-4" />
              {loading ? "Recherche…" : "Rechercher"}
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-2.5 text-xs">
          <label className="flex items-center gap-2 text-ink cursor-pointer">
            <input
              type="checkbox"
              checked={pmeOnly}
              onChange={(e) => setPmeOnly(e.target.checked)}
            />
            <span>
              <strong>PME &lt; 250 salariés uniquement</strong>
              {targetContract === "alternance" ? " (éligibles aides alternance)" : ""}
            </span>
          </label>
          <label className="flex items-center gap-2 text-ink cursor-pointer">
            <input type="checkbox" checked={includeEi} onChange={(e) => setIncludeEi(e.target.checked)} />
            <span>Inclure cabinets, pharmacies &amp; artisans employeurs (EI)</span>
          </label>
          {targetContract === "alternance" ? (
            <div className="flex items-center gap-2">
              <label htmlFor="sirene-degree" className="text-ink-secondary">
                Niveau :
              </label>
              <select
                id="sirene-degree"
                value={degreeLevel}
                onChange={(e) => setDegreeLevel(e.target.value as "bac3_5" | "bac2" | "cap_bac")}
                className="rounded border border-hairline bg-canvas px-2 py-1 text-xs text-ink"
              >
                <option value="bac3_5">Bac+3 à Bac+5</option>
                <option value="bac2">Bac+2</option>
                <option value="cap_bac">CAP / Bac</option>
              </select>
            </div>
          ) : null}
        </div>
      </form>

      {error ? <ErrorBanner message={error} /> : null}
      {companies.length === 0 && !loading ? (
        <EmptyState
          title="Trouve des PME qui recrutent autour de toi"
          description="Clique sur une recherche rapide ci-dessus ou tape un domaine + ta ville (données officielles d'entreprises actives)."
        />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {companies.map((c) => (
            <article
              key={`${c.source}-${c.siret || c.name}`}
              className="rounded-md border border-hairline bg-surface p-4 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  {c.annuaire_url ? (
                    <a
                      href={c.annuaire_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-ink hover:text-editorial hover:underline"
                    >
                      {c.name}
                      <ExternalLink className="ml-1 inline h-3 w-3 align-text-top text-ink-muted" />
                    </a>
                  ) : (
                    <h3 className="font-medium text-ink">{c.name}</h3>
                  )}
                  <p className="text-xs text-ink-secondary">
                    {c.city} ({c.department})
                    {c.employees_label ? ` · ${c.employees_label}` : ""}
                  </p>
                </div>
                <div className="flex shrink-0 flex-wrap items-center justify-end gap-1">
                  {typeof c.hiring_potential === "number" ? (
                    <Badge tone="accent">
                      Potentiel {Math.round(c.hiring_potential)} %
                    </Badge>
                  ) : null}
                  {c.is_pme !== undefined ? (
                    <Badge tone={c.is_pme ? "ok" : "neutral"}>
                      {c.is_pme
                        ? targetContract === "alternance"
                          ? `PME · jusqu'à ${c.aid_amount_eur ?? c.net_aid_eur ?? 2000} € d'aide`
                          : "PME (< 250 sal.)"
                        : c.aid_amount_eur && c.aid_amount_eur > 0
                          ? "Grande entreprise"
                          : "Effectif non communiqué"}
                    </Badge>
                  ) : null}
                </div>
              </div>
              {c.naf ? <p className="text-[11px] text-ink-muted">Code activité : {c.naf}</p> : null}
              {targetContract === "alternance" && c.alternance_pitch ? (
                <p className="rounded border border-hairline bg-canvas px-2.5 py-2 text-xs text-editorial">
                  {c.alternance_pitch}
                </p>
              ) : null}
              <div className="flex flex-wrap items-center justify-between gap-1.5 pt-1">
                <div className="flex flex-wrap gap-1.5 text-[11px]">
                  {c.annuaire_url ? (
                    <a
                      href={c.annuaire_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-1 text-ink-secondary hover:text-ink"
                    >
                      <ExternalLink className="h-3 w-3" />
                      Fiche entreprise
                    </a>
                  ) : null}
                  {c.website_search_url ? (
                    <a
                      href={c.website_search_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-1 text-ink-secondary hover:text-ink"
                    >
                      Site
                    </a>
                  ) : null}
                  {c.linkedin_search_url ? (
                    <a
                      href={c.linkedin_search_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 rounded border border-hairline bg-canvas px-2 py-1 text-ink-secondary hover:text-ink"
                    >
                      LinkedIn
                    </a>
                  ) : null}
                  <Button type="button" variant="ghost" size="sm" onClick={() => void handleCopyScript(c)}>
                    <Copy className="h-3 w-3" />
                    Accroche
                  </Button>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={creatingKey === `${c.source}-${c.siret || c.name}`}
                  onClick={() => void handleCreateSpontaneous(c)}
                >
                  <FilePlus2 className="h-3.5 w-3.5" />
                  {creatingKey === `${c.source}-${c.siret || c.name}`
                    ? "Création…"
                    : "Préparer dossier"}
                </Button>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
