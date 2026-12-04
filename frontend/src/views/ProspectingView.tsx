import { useEffect, useState } from "react";
import { SirenePanel } from "../components/SirenePanel";
import { LoadingSkeleton } from "../components/UiPrimitives";
import { api } from "../lib/api";
import type { NotifyFn, StatusResponse } from "../lib/types";

export function ProspectingView({
  status,
  onCreatedOffer,
  notify,
}: {
  status: StatusResponse | null;
  onCreatedOffer: (offerId: string) => void;
  notify: NotifyFn;
}) {
  const [defaultCity, setDefaultCity] = useState("");
  const [defaultPreset, setDefaultPreset] = useState("");
  const [setupLoaded, setSetupLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    api
      .getSetup()
      .then((setup) => {
        if (!active) return;
        const firstZone = setup.zones?.[0]?.name?.trim();
        if (firstZone) setDefaultCity(firstZone);
        if (setup.preset) setDefaultPreset(setup.preset);
      })
      .catch(() => {
        // fallback handled below
      })
      .finally(() => {
        if (active) setSetupLoaded(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const defaultContract =
    status?.contracts?.[0] === "job" ? "job_etudiant" : status?.contracts?.[0] || "stage";

  return (
    <div className="space-y-6">
      <div className="border-b border-hairline pb-5">
        <h1 className="font-editorial text-3xl font-medium text-ink">Prospection PME</h1>
        <p className="mt-1 text-sm text-ink-secondary">
          Repère des entreprises actives autour de toi pour envoyer des candidatures spontanées ciblées (sans annonce publiée).
        </p>
      </div>

      {!setupLoaded ? (
        <LoadingSkeleton rows={3} />
      ) : (
        <SirenePanel
          defaultCity={defaultCity || "Paris"}
          defaultContract={defaultContract}
          defaultPreset={defaultPreset || "it_infra_cyber"}
          onCreatedOffer={onCreatedOffer}
          notify={notify}
        />
      )}
    </div>
  );
}
