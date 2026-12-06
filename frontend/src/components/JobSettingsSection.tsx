import { useState, type SetStateAction } from "react";
import { Plus, X } from "lucide-react";
import {
  AVAILABILITY_PRESETS,
  QUICK_AVAILABILITY_SLOTS,
  WEEKDAY_SLOTS,
  previewJobAvailability,
  type JobAvailabilityDraft,
} from "../lib/setupDraft";
import type { SetupZone } from "../lib/types";
import { Button } from "./UiPrimitives";
import { ZonePickerField } from "./ZonePickerField";

export type { JobAvailabilityDraft };

export function JobSettingsSection({
  jobZones,
  onChangeJobZones,
  jobRadiusKm,
  onChangeJobRadiusKm,
  availability,
  onChangeAvailability,
}: {
  jobZones: SetupZone[];
  onChangeJobZones: (zones: SetupZone[]) => void;
  jobRadiusKm: number;
  onChangeJobRadiusKm: (km: number) => void;
  availability: JobAvailabilityDraft;
  onChangeAvailability: (next: SetStateAction<JobAvailabilityDraft>) => void;
}) {
  const [rejectDraft, setRejectDraft] = useState("");
  const preview = previewJobAvailability(availability);

  const toggleSlot = (slotId: string) => {
    onChangeAvailability((prev) => {
      const exists = prev.slots.includes(slotId);
      const nextSlots = exists ? prev.slots.filter((s) => s !== slotId) : [...prev.slots, slotId];
      return {
        ...prev,
        slots: nextSlots,
        exclude_sunday: slotId === "dimanche" && !exists ? false : prev.exclude_sunday,
      };
    });
  };

  const addRejectKeyword = () => {
    const clean = rejectDraft.trim().toLowerCase();
    if (!clean) return;
    onChangeAvailability((prev) => {
      const list = prev.extra_reject_keywords || [];
      return list.includes(clean) ? prev : { ...prev, extra_reject_keywords: [...list, clean] };
    });
    setRejectDraft("");
  };

  return (
    <section className="space-y-4 rounded-md border border-hairline bg-surface p-5">
      <div>
        <h3 className="font-editorial text-lg font-medium text-ink">
          Disponibilités &amp; périmètre Job étudiant
        </h3>
        <p className="mt-0.5 text-xs text-ink-secondary">
          Utilisé pour filtrer les horaires compatibles avec tes cours et adapter tes lettres de
          motivation.
        </p>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <label htmlFor="setup-job-radius" className="block text-xs font-medium text-ink-secondary">
            Rayon job étudiant (km)
          </label>
          <input
            id="setup-job-radius"
            type="number"
            min={1}
            max={150}
            value={jobRadiusKm}
            onChange={(e) => onChangeJobRadiusKm(Math.max(1, Number(e.target.value) || 15))}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-sm text-ink"
          />
        </div>
        <div>
          <label htmlFor="setup-max-hours" className="block text-xs font-medium text-ink-secondary">
            Heures max / semaine
          </label>
          <input
            id="setup-max-hours"
            type="number"
            min={4}
            max={40}
            value={availability.max_weekly_hours}
            onChange={(e) => {
              const val = Math.max(4, Math.min(40, Number(e.target.value) || 24));
              onChangeAvailability((prev) => ({ ...prev, max_weekly_hours: val }));
            }}
            className="mt-1 w-full rounded-md border border-hairline bg-canvas px-2.5 py-1.5 font-mono text-sm text-ink"
          />
        </div>
      </div>

      <div className="space-y-3 rounded-md border border-hairline bg-canvas p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-xs font-semibold text-ink">Créneaux disponibles</span>
          <div className="flex flex-wrap gap-1.5">
            {AVAILABILITY_PRESETS.map((p) => (
              <button
                key={p.id}
                type="button"
                onClick={() => onChangeAvailability((prev) => ({ ...prev, ...p.patch }))}
                className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] font-medium text-ink-secondary hover:text-ink cursor-pointer"
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {QUICK_AVAILABILITY_SLOTS.map((slot) => {
            const active = availability.slots.includes(slot.id);
            return (
              <button
                key={slot.id}
                type="button"
                aria-pressed={active}
                onClick={() => toggleSlot(slot.id)}
                className={`rounded-full border px-2.5 py-1 text-xs cursor-pointer ${
                  active
                    ? "border-editorial bg-editorial text-on-accent font-medium"
                    : "border-hairline bg-surface text-ink-secondary hover:text-ink"
                }`}
              >
                {slot.label}
              </button>
            );
          })}
        </div>

        <div className="grid gap-2 sm:grid-cols-2 text-xs text-ink-secondary pt-1">
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={availability.part_time_only}
              onChange={(e) => {
                const checked = e.target.checked;
                onChangeAvailability((prev) => ({ ...prev, part_time_only: checked }));
              }}
            />
            Temps partiel compatible cours uniquement
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={availability.exclude_sunday}
              onChange={(e) => {
                const checked = e.target.checked;
                onChangeAvailability((prev) => ({
                  ...prev,
                  exclude_sunday: checked,
                  slots: checked ? prev.slots.filter((s) => s !== "dimanche") : prev.slots,
                }));
              }}
            />
            Exclure le travail le dimanche
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={availability.exclude_long_weekday_shifts}
              onChange={(e) => {
                const checked = e.target.checked;
                onChangeAvailability((prev) => ({ ...prev, exclude_long_weekday_shifts: checked }));
              }}
            />
            Exclure les journées complètes en semaine
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={availability.allow_seasonal_full_time}
              onChange={(e) => {
                const checked = e.target.checked;
                onChangeAvailability((prev) => ({ ...prev, allow_seasonal_full_time: checked }));
              }}
            />
            Temps plein autorisé pendant les vacances
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={(availability.job_categories || []).includes("childcare_tutoring")}
              onChange={(e) => {
                const on = e.target.checked;
                onChangeAvailability((prev) => {
                  const cur = (prev.job_categories || []).filter((c) => c !== "childcare_tutoring");
                  return { ...prev, job_categories: on ? [...cur, "childcare_tutoring"] : cur };
                });
              }}
            />
            Inclure garde d&apos;enfants &amp; soutien scolaire
          </label>
          <label className="inline-flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={(availability.job_categories || []).includes("healthcare_social")}
              onChange={(e) => {
                const on = e.target.checked;
                onChangeAvailability((prev) => {
                  const cur = (prev.job_categories || []).filter((c) => c !== "healthcare_social");
                  return { ...prev, job_categories: on ? [...cur, "healthcare_social"] : cur };
                });
              }}
            />
            Inclure santé, hôpital, EHPAD &amp; pharmacie (ASH/IFSI)
          </label>
        </div>

        <p className="rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink-secondary">
          <strong className="text-ink">Phrase lettre :</strong> {preview.letter}
        </p>

        <details className="border-t border-hairline pt-2.5 text-xs">
          <summary className="cursor-pointer font-medium text-ink-secondary hover:text-ink">
            Affiner par demi-journée, zones dédiées ou mots exclus
          </summary>
          <div className="mt-3 space-y-3">
            <label className="inline-flex items-center gap-1.5 text-xs text-ink-secondary cursor-pointer">
              <input
                type="checkbox"
                checked={availability.flexible_with_timetable}
                onChange={(e) => {
                  const checked = e.target.checked;
                  onChangeAvailability((prev) => ({ ...prev, flexible_with_timetable: checked }));
                }}
              />
              En fonction de mon emploi du temps
            </label>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
              {WEEKDAY_SLOTS.map((w) => (
                <div key={w.day} className="rounded border border-hairline bg-surface p-2 space-y-1.5 text-xs">
                  <div className="font-mono text-[11px] font-semibold text-ink">{w.day}</div>
                  <div className="flex gap-1">
                    {(
                      [
                        { id: w.am, label: "Matin" },
                        { id: w.pm, label: "Après-midi" },
                      ] as const
                    ).map((part) => {
                      const on = availability.slots.includes(part.id);
                      return (
                        <button
                          key={part.id}
                          type="button"
                          aria-pressed={on}
                          aria-label={`${w.day} ${part.label}`}
                          onClick={() => toggleSlot(part.id)}
                          className={`flex-1 rounded border px-1.5 py-1 text-[11px] cursor-pointer ${
                            on
                              ? "border-editorial bg-editorial text-on-accent font-medium"
                              : "border-hairline bg-canvas text-ink-secondary hover:text-ink"
                          }`}
                        >
                          {part.label === "Matin" ? "Mat" : "Apm"}
                        </button>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>

            <div>
              <label htmlFor="avail-note" className="block text-xs font-medium text-ink-secondary">
                Précision horaire libre (optionnelle)
              </label>
              <input
                id="avail-note"
                type="text"
                value={availability.availability_note}
                onChange={(e) => {
                  const val = e.target.value;
                  onChangeAvailability((prev) => ({ ...prev, availability_note: val }));
                }}
                placeholder="Ex : disponible dès 17h en semaine"
                className="mt-1 w-full rounded border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink"
              />
            </div>

            <ZonePickerField
              inputId="setup-job-zone-input"
              label={`Villes dédiées Job étudiant${jobZones.length === 0 ? " (par défaut : mêmes villes que ci-dessus)" : ""}`}
              placeholder="Ajouter une ville proche du campus…"
              zones={jobZones}
              defaultKm={jobRadiusKm || 15}
              inputBgClass="bg-surface"
              chipBgClass="bg-surface"
              onChangeZones={onChangeJobZones}
            />

            <div className="space-y-1.5">
              <label htmlFor="job-reject-kw" className="block text-xs font-medium text-ink-secondary">
                Mots-clés exclus en Job étudiant
              </label>
              <div className="flex gap-1.5">
                <input
                  id="job-reject-kw"
                  type="text"
                  value={rejectDraft}
                  onChange={(e) => setRejectDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      addRejectKeyword();
                    }
                  }}
                  placeholder="Ex : plonge, nuit, porte-à-porte…"
                  className="flex-1 rounded border border-hairline bg-surface px-2.5 py-1 text-xs text-ink"
                />
                <Button type="button" variant="secondary" size="sm" onClick={addRejectKeyword}>
                  <Plus className="h-3.5 w-3.5" />
                </Button>
              </div>
              {(availability.extra_reject_keywords || []).length > 0 ? (
                <div className="flex flex-wrap gap-1.5">
                  {(availability.extra_reject_keywords || []).map((kw) => (
                    <span
                      key={kw}
                      className="inline-flex items-center gap-1 rounded border border-hairline bg-surface px-2 py-0.5 text-xs text-ink"
                    >
                      {kw}
                      <button
                        type="button"
                        onClick={() =>
                          onChangeAvailability((prev) => ({
                            ...prev,
                            extra_reject_keywords: (prev.extra_reject_keywords || []).filter(
                              (x) => x !== kw,
                            ),
                          }))
                        }
                        className="text-ink-muted hover:text-err cursor-pointer"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                </div>
              ) : null}
            </div>
          </div>
        </details>
      </div>
    </section>
  );
}
