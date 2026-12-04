import { useEffect, useState } from "react";
import { SirenePanel } from "../components/SirenePanel";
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
  const [defaultCity, setDefaultCity] = useState("Paris");
  const [defaultPreset, setDefaultPreset] = useState("it_infra_cyber");

  useEffect(() => {
    api
      .getSetup()
      .then((setup) => {
        const firstZone = setup.zones?.[0]?.name?.trim();
        if (firstZone) setDefaultCity(firstZone);
        if (setup.preset) setDefaultPreset(setup.preset);
      })
      .catch(() => {
        // fallback defaults
      });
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

      <SirenePanel
        defaultCity={defaultCity}
        defaultContract={defaultContract}
        defaultPreset={defaultPreset}
        onCreatedOffer={onCreatedOffer}
        notify={notify}
      />
    </div>
  );
}
