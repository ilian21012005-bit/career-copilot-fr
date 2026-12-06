export interface SourceMeta {
  label: string;
  isDirect: boolean;
  isAggregator: boolean;
}

const AGGREGATOR_HOSTS = ["hellowork.com", "indeed.com", "indeed.fr", "jooble.org", "meteojob.com"];

export const PRESET_PROSPECT_DEFAULTS: Record<
  string,
  { initial: string; chips: { label: string; query: string }[] }
> = {
  business_marketing: {
    initial: "marketing communication",
    chips: [
      { label: "Marketing & Com", query: "marketing communication" },
      { label: "Commerce & Vente", query: "commerce vente" },
      { label: "Conseil & Gestion", query: "conseil gestion finance" },
    ],
  },
  engineering_industry: {
    initial: "ingénierie industrie",
    chips: [
      { label: "Ingénierie & R&D", query: "ingénierie industrie" },
      { label: "Électronique & Embarqué", query: "électronique automatisme" },
      { label: "Logistique & Supply", query: "logistique supply chain" },
    ],
  },
  student_job_only: {
    initial: "commerce accueil",
    chips: [
      { label: "Commerce & Retail", query: "commerce vente" },
      { label: "Librairie & Culture", query: "librairie culture" },
      { label: "Restauration & Accueil", query: "restauration accueil" },
    ],
  },
  software_data: {
    initial: "développement logiciel",
    chips: [
      { label: "Développement & Web", query: "développement logiciel" },
      { label: "Data & IA", query: "data intelligence artificielle" },
      { label: "Informatique & Cloud", query: "informatique" },
    ],
  },
  it_infra_cyber: {
    initial: "informatique",
    chips: [
      { label: "Informatique & Cyber", query: "informatique" },
      { label: "Réseaux & Support", query: "support informatique" },
      { label: "Commerce & Retail", query: "commerce vente" },
    ],
  },
  general_custom: {
    initial: "conseil juridique santé hôtellerie",
    chips: [
      { label: "Droit & Juridique", query: "cabinet avocat juridique" },
      { label: "Santé & Pharmacie", query: "pharmacie clinique santé" },
      { label: "Hôtellerie & Culture", query: "hôtel tourisme culture" },
    ],
  },
};

export function buildShortEmailMessage(
  offer: { title: string; company?: string },
  hasLetterPdf: boolean,
  candidateName: string,
): string {
  const company = offer.company || "votre équipe";
  const attachments = hasLetterPdf
    ? "Vous trouverez ci-joint mon CV ainsi que ma lettre de motivation au format PDF."
    : "Vous trouverez ci-joint mon CV au format PDF.";
  const lines = [
    "Bonjour,",
    "",
    `Je vous adresse ma candidature pour le poste « ${offer.title} » chez ${company}.`,
    attachments,
    "Je reste disponible pour échanger lors d'un entretien.",
    "",
    "Bien cordialement,",
  ];
  if (candidateName.trim()) lines.push(candidateName.trim());
  return lines.join("\n");
}

export function buildSpontaneousContactScript(
  company: { name: string; city?: string; is_pme?: boolean; net_aid_eur?: number },
  contract: string,
): string {
  const loc = company.city || "France";
  if (contract === "alternance") {
    const aid =
      company.is_pme && (company.net_aid_eur ?? 0) > 0
        ? `Votre entreprise de moins de 250 salariés bénéficie encore de ${company.net_aid_eur} € net d'aide à l'embauche (Décret n° 2026-168).`
        : "Je reste disponible pour échanger sur mon parcours et mes réalisations concrètes.";
    return `Bonjour,\nJe suis actuellement à la recherche d'une alternance chez ${company.name} (${loc}).\n${aid} Pourrais-je vous transmettre mon CV 1 page ?`;
  }
  if (contract === "job_etudiant" || contract === "job") {
    return `Bonjour,\nJe suis actuellement à la recherche d'un job étudiant chez ${company.name} (${loc}).\nJe suis disponible à temps partiel (soirs, week-ends ou vacances scolaires) pour renforcer votre équipe. Pourrais-je vous transmettre mon CV 1 page ?`;
  }
  return `Bonjour,\nJe suis actuellement à la recherche d'un stage chez ${company.name} (${loc}).\nJe reste disponible pour échanger sur mes compétences et contribuer à vos projets. Pourrais-je vous transmettre mon CV 1 page ?`;
}

export function defaultContractFor(contracts?: string[] | null): string {
  if (contracts?.length === 1) {
    if (contracts[0] === "job") return "job_etudiant";
    if (contracts[0] === "alternance") return "alternance";
  }
  return "stage";
}

export function externalOfferUrl(offer: {
  url?: string;
  apply_url?: string | null;
}): string | null {
  const candidate = (offer.apply_url || offer.url || "").trim();
  if (!candidate.startsWith("https://")) return null;
  if (candidate.startsWith("https://manual.local/")) return null;
  return candidate;
}

export function exportApplicationsCsv(
  applications: {
    applied_at: string;
    company: string;
    title: string;
    status: string;
    channel: string;
    url?: string;
  }[],
  formatChannel: (raw: string) => string,
): void {
  const safe = (v: unknown) => {
    const s = String(v ?? "").replace(/\r?\n/g, " ").trim();
    const guarded = /^[=+\-@\t]/.test(s) ? `'${s}` : s;
    return `"${guarded.replace(/"/g, '""')}"`;
  };
  const header = ["Date", "Entreprise", "Poste", "Statut", "Canal", "URL"];
  const rows = applications.map((a) => [
    safe((a.applied_at || "").slice(0, 10)),
    safe(a.company),
    safe(a.title),
    safe(a.status),
    safe(formatChannel(a.channel)),
    safe(a.url || ""),
  ]);
  const csv = "\uFEFF" + [header.join(";"), ...rows.map((r) => r.join(";"))].join("\r\n");
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `suivi-candidatures-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(url);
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
  label: "Fort" | "Moyen" | "À vérifier";
  tone: "ok" | "warm" | "neutral";
} {
  if (score >= 70) return { label: "Fort", tone: "ok" };
  if (score >= 50) return { label: "Moyen", tone: "warm" };
  return { label: "À vérifier", tone: "neutral" };
}

export function formatShortContract(contract: string): string {
  const low = (contract || "").trim().toLowerCase();
  if (!low) return "";
  if (low.includes("job")) return "Job";
  if (low.includes("altern")) return "Alternance";
  if (low.includes("stage") || low.includes("intern")) return "Stage";
  return contract.trim();
}

const KNOWN_ESN_NAMES = [
  "capgemini",
  "sopra steria",
  "sopra",
  "alten",
  "altran",
  "akka",
  "akkodis",
  "atos",
  "eviden",
  "cgi",
  "accenture",
  "devoteam",
  "wavestone",
  "onepoint",
  "aubay",
  "sii",
  "neurones",
  "inetum",
  "gfi",
  "extia",
  "astek",
  "open",
  "talan",
  "assystem",
  "expleo",
  "randstad",
  "adecco",
  "manpower",
  "michael page",
  "page personnel",
  "hays",
  "expectra",
  "robert half",
  "robert walters",
  "fed it",
  "silkhom",
  "externatic",
  "seyos",
  "upwiser",
];

const ESN_DESC_RE =
  /\b(?:entreprise de services du num[eé]rique|\besn\b|\bssii\b|soci[eé]t[eé] de conseil en ing[eé]nierie|cabinet de recrutement|pour l['’]un de nos clients|pour le compte de notre client)\b/i;

export function isLikelyEsnOffer(offer: {
  company?: string;
  title?: string;
  description?: string;
}): boolean {
  const companyLow = (offer.company || "").toLowerCase();
  if (
    KNOWN_ESN_NAMES.some((name) => {
      const idx = companyLow.indexOf(name);
      if (idx === -1) return false;
      const before = idx === 0 || !/[a-z0-9]/.test(companyLow[idx - 1]);
      const afterPos = idx + name.length;
      const after = afterPos === companyLow.length || !/[a-z0-9]/.test(companyLow[afterPos]);
      return before && after;
    })
  ) {
    return true;
  }
  const blob = `${offer.title || ""} ${offer.description || ""}`;
  return ESN_DESC_RE.test(blob);
}

const VIGILANCE_REASON_RE =
  /écart|ecart|\bhors\b|ce n'est pas|incompatib|durée et dates|duree et dates|à vérifier|a verifier|non confirmé|non confirme|vérification nécessaire|verification necessaire|vérification recommandée|verification recommandee|à confirmer|a confirmer|aucune compétence|aucune competence|bac\s*\+\s*5\s*demandé|bac\s*\+\s*4\/5\s*demandé|bac\s*\+\s*5\/ingé|bac\s*\+\s*5\s*\/\s*fin|bac\s*\+\s*5\/master|master\s*2?\s*demandé|niveau demandé au-dessus|doctorat|expérience exigée|experience exigee|expérience significative|experience significative|école d['’]ingénieur|ecole d['’]ingenieur|poursuite cdi|intitulé éloigné|intitule eloigne|mission éloignée|mission eloignee|orientation éloignée|orientation eloignee|poste hors périmètre|poste hors perimetre|mission grc|annonce ancienne|plus de deux semaines|plafonn|plafond|pénalité|penalite|poste écarté|poste ecarte|mot-clé exclu|mot-cle exclu|certification|dimanche|sans accord|imprécis|imprecis|\bexclu\b|stage écarté|stage ecarte|alternance écartée|alternance ecartee|job étudiant écarté|job etudiant ecarte|plus courte que la convention|au-delà de la convention|au-dela de la convention|négocier|negocier|gratification minimale|plafond légal|plafond legal|vérifier l'employeur|verifier l'employeur|statut indépendant|statut independant/i;

export function partitionOfferReasons(reasons: string[]): {
  positives: string[];
  warnings: string[];
} {
  const positives: string[] = [];
  const warnings: string[] = [];
  for (const raw of reasons || []) {
    const item = String(raw || "").trim();
    if (!item) continue;
    if (VIGILANCE_REASON_RE.test(item)) warnings.push(item);
    else positives.push(item);
  }
  return { positives, warnings };
}
