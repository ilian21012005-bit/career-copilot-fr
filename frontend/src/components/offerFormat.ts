export interface SourceMeta {
  label: string;
  isDirect: boolean;
  isAggregator: boolean;
}

const AGGREGATOR_HOSTS = ["hellowork.com", "indeed.com", "indeed.fr", "jooble.org", "meteojob.com"];

export function externalOfferUrl(offer: {
  url?: string;
  apply_url?: string | null;
}): string | null {
  const candidate = (offer.apply_url || offer.url || "").trim();
  if (!candidate.startsWith("https://")) return null;
  if (candidate.startsWith("https://manual.local/")) return null;
  return candidate;
}

export function formatSourceLabel(url: string, applyMode?: string): SourceMeta {
  let host = "";
  try {
    host = new URL(url).hostname.toLowerCase().replace(/^www\./, "");
  } catch {
    host = "";
  }
  const mode = (applyMode || "").toLowerCase();

  if (host.includes("smartrecruiters.com") || mode === "smartrecruiters") {
    return { label: "SmartRecruiters", isDirect: true, isAggregator: false };
  }
  if (host.includes("ashbyhq.com") || mode === "ashby") {
    return { label: "Ashby", isDirect: true, isAggregator: false };
  }
  if (host.includes("greenhouse.io") || mode === "greenhouse") {
    return { label: "Greenhouse", isDirect: true, isAggregator: false };
  }
  if (host.includes("lever.co") || mode === "lever") {
    return { label: "Lever", isDirect: true, isAggregator: false };
  }
  if (host.includes("teamtailor.com") || mode === "teamtailor") {
    return { label: "Teamtailor", isDirect: true, isAggregator: false };
  }
  if (host.includes("recruitee.com") || mode === "recruitee") {
    return { label: "Recruitee", isDirect: true, isAggregator: false };
  }
  if (host.includes("choisirleservicepublic.gouv.fr") || mode === "csp") {
    return { label: "Service Public", isDirect: true, isAggregator: false };
  }
  if (host.includes("francetravail.fr")) {
    return { label: "France Travail", isDirect: false, isAggregator: false };
  }
  if (AGGREGATOR_HOSTS.some((agg) => host === agg || host.endsWith(`.${agg}`))) {
    return { label: "Agrégateur", isDirect: false, isAggregator: true };
  }
  if (host.includes("datadoghq.com") || host.includes("almond.eu") || host.includes("indy.fr")) {
    return { label: "Site carrière", isDirect: true, isAggregator: false };
  }
  if (!host || host === "manual.local" || mode === "manual") {
    return { label: "Import manuel", isDirect: false, isAggregator: false };
  }
  return {
    label: host || "Annonce directe",
    isDirect: Boolean(host),
    isAggregator: false,
  };
}

export function formatRelativeAge(isoDate: string): string {
  const raw = (isoDate || "").trim();
  if (!raw) return "";
  const parsed = Date.parse(raw.includes("T") ? raw : `${raw.slice(0, 10)}T12:00:00Z`);
  if (!Number.isFinite(parsed)) return "";
  const diffDays = Math.max(0, Math.floor((Date.now() - parsed) / 86_400_000));
  if (diffDays === 0) return "Auj.";
  if (diffDays === 1) return "Hier";
  if (diffDays < 30) return `${diffDays} j`;
  return `${Math.floor(diffDays / 30)} mois`;
}

export function scoreTier(score: number): {
  label: "Fort" | "Moyen" | "Faible";
  tone: "ok" | "warm" | "neutral";
} {
  if (score >= 70) return { label: "Fort", tone: "ok" };
  if (score >= 50) return { label: "Moyen", tone: "warm" };
  return { label: "Faible", tone: "neutral" };
}

export function formatShortContract(contract: string): string {
  const low = (contract || "").trim().toLowerCase();
  if (!low) return "";
  if (low.includes("job")) return "Job";
  if (low.includes("altern")) return "Alternance";
  if (low.includes("stage") || low.includes("intern")) return "Stage";
  return contract.trim();
}
