import {
  DEMO_AI_PRESETS,
  DEMO_APPLICATIONS,
  DEMO_CITIES,
  DEMO_COMPANIES,
  DEMO_CVS,
  DEMO_FOLLOWUPS,
  DEMO_INITIAL_LETTERS,
  DEMO_OFFERS,
  DEMO_SETTINGS,
  DEMO_SETUP,
  DEMO_SOURCES,
} from "./demoFixtures";
import type {
  AnalyticsResponse,
  ApplicationListResponse,
  ApplicationSummary,
  CvVaultSlot,
  FollowupCandidate,
  InterviewPrepBrief,
  OfferDetail,
  OfferStatus,
  QualitySummaryResponse,
  RadarStatusResponse,
  RuntimeSettingsResponse,
  RuntimeSettingsUpdateRequest,
  SetupStatusResponse,
  StatusResponse,
} from "./types";

export function createDemoMockApi() {
  let offers: OfferDetail[] = DEMO_OFFERS.map((o) => ({ ...o, reasons: [...o.reasons], gaps: [...o.gaps] }));
  const letters: Record<string, string> = { ...DEMO_INITIAL_LETTERS };
  let applications: ApplicationSummary[] = DEMO_APPLICATIONS.map((a) => ({ ...a }));
  let followups: FollowupCandidate[] = DEMO_FOLLOWUPS.map((f) => ({ ...f }));
  let cvs: CvVaultSlot[] = DEMO_CVS.map((c) => ({ ...c }));
  let setup: SetupStatusResponse = {
    ...DEMO_SETUP,
    candidate: { ...DEMO_SETUP.candidate },
    owned_skills: [...DEMO_SETUP.owned_skills],
    facts: [...DEMO_SETUP.facts],
  };
  let settings: RuntimeSettingsResponse = { ...DEMO_SETTINGS };

  const computeStatus = (): StatusResponse => {
    const byStatus: Record<string, number> = {};
    const byZone: Record<string, number> = {};
    let active = 0;
    let kitsTotal = 0;
    for (const o of offers) {
      byStatus[o.status] = (byStatus[o.status] || 0) + 1;
      byZone[o.zone || "Autres"] = (byZone[o.zone || "Autres"] || 0) + 1;
      if (o.status !== "ignored" && o.status !== "rejected") active += 1;
      if (o.has_kit && ["new", "shortlist", "prepared", "to_finish"].includes(o.status)) kitsTotal += 1;
    }
    return {
      service: "career-copilot-fr",
      version: "6.0.0",
      schema_version: 2,
      workspace_label: "demo",
      candidate_name: setup.candidate.full_name || "Alex Martin",
      profile_configured: true,
      preset_id: setup.preset,
      contracts: setup.contracts,
      db_ok: true,
      offers_active: active,
      applications_total: applications.length,
      last_run_at: "2026-12-04T09:15:00Z",
      last_auto_success_at: "2026-12-04T09:15:00Z",
      last_summary: "4 offres de démonstration (sandbox statique)",
      counts: {
        offers_total: offers.length,
        offers_by_status: byStatus,
        offers_by_zone: byZone,
        kits_total: kitsTotal,
        applications_sent: applications.length,
        applied_today: 0,
      },
      checked_at: new Date().toISOString(),
    };
  };

  const getOfferOrThrow = (id: string): OfferDetail => {
    const found = offers.find((o) => o.id === id);
    if (!found) throw new Error(`Offre introuvable : ${id}`);
    return found;
  };

  const radarStatus = (): RadarStatusResponse => ({
    enabled: settings.radar_enabled,
    interval_minutes: settings.radar_interval_minutes,
    prepare_kits: settings.radar_prepare_kits,
    thread_active: false,
    profile_configured: true,
    last_tick_at: "2026-12-04T09:15:00Z",
    next_tick_at: null,
    last_run_id: 1,
    last_status: "completed",
    last_error: "",
  });

  return {
    getStatus: async (_tokenOverride?: string): Promise<StatusResponse> => computeStatus(),
    getQuality: async (): Promise<QualitySummaryResponse> => ({
      checked_at: new Date().toISOString(),
      metrics: { offers: offers.length, applications: applications.length, applications_7d: 1 },
      issues: [],
    }),
    getAnalytics: async (): Promise<AnalyticsResponse> => ({
      kpis: {
        offers_total: offers.length,
        applications_total: applications.length,
        reply_total: applications.filter((a) => a.status === "replied").length,
      },
      freshness: [{ label: "Démo statique GitHub Pages", status: "fresh", age_hours: 1 }],
      application_statuses: [
        { label: "Envoyées", value: applications.filter((a) => a.status === "applied").length },
        { label: "Réponses", value: applications.filter((a) => a.status === "replied").length },
      ],
    }),
    getFollowups: async (dueOnly = false) => {
      const items = dueOnly ? followups.filter((f) => f.is_due) : followups;
      return { count_due: followups.filter((f) => f.is_due).length, candidates: items };
    },
    acknowledgeFollowup: async (offerId: string) => {
      followups = followups.filter((f) => f.offer_id !== offerId);
      return { ok: true, offer_id: offerId, acknowledged_at: new Date().toISOString() };
    },
    getRun: async (runId: number) => ({
      id: runId,
      run_id: runId,
      kind: "daily" as const,
      status: "completed",
      started_at: new Date().toISOString(),
      finished_at: new Date().toISOString(),
      duration_seconds: 1.2,
      summary: "Collecte simulée terminée (mode démo statique).",
      error_code: "",
      synced_messages: 0,
    }),
    triggerDailyRun: async () => ({ run_id: 42, status: "completed" }),
    listOffers: async (params: {
      q?: string;
      track?: string;
      zone?: string;
      status?: string;
      minScore?: number;
      eligible?: boolean;
      limit?: number;
      offset?: number;
      sort?: "score" | "priority" | "recent";
    }) => {
      let filtered = [...offers];
      if (params.q) {
        const ql = params.q.toLowerCase();
        filtered = filtered.filter((o) =>
          `${o.title} ${o.company} ${o.city}`.toLowerCase().includes(ql),
        );
      }
      if (params.track) filtered = filtered.filter((o) => o.contract === params.track);
      if (params.zone) filtered = filtered.filter((o) => o.zone === params.zone);
      if (params.status) filtered = filtered.filter((o) => o.status === params.status);
      if (params.minScore && params.minScore > 0) filtered = filtered.filter((o) => o.score >= params.minScore!);
      if (params.eligible) filtered = filtered.filter((o) => o.status !== "ignored" && o.status !== "rejected");
      filtered.sort((a, b) => b.score - a.score);
      const offset = params.offset || 0;
      const sliced = filtered.slice(offset, offset + (params.limit ?? 50));
      return { total: filtered.length, offset, items: sliced };
    },
    getOffer: async (id: string) => getOfferOrThrow(id),
    updateOfferStatus: async (id: string, status: OfferStatus, note = "") => {
      const target = getOfferOrThrow(id);
      target.status = status;
      if (note) target.notes = note;
      return { ...target };
    },
    importOffer: async (payload: { url?: string; title?: string; company?: string; city?: string; contract?: string; text?: string }) => {
      const created: OfferDetail = {
        ...DEMO_OFFERS[0],
        id: `demo-import-${Date.now()}`,
        url: payload.url || "https://example.org/offres/import-demo",
        apply_url: payload.url || "https://example.org/offres/import-demo",
        title: payload.title || "Offre importée (Démo)",
        company: payload.company || "Entreprise Exemple",
        city: payload.city || "Lyon",
        contract: payload.contract || "stage",
        score: 85,
        status: "new",
        has_kit: false,
        description: payload.text || "Offre ajoutée dans la session démo en mémoire.",
      };
      offers = [created, ...offers];
      return { ok: true, offer: created as unknown as Record<string, unknown> };
    },
    listCvs: async () => ({ items: cvs, any_uploaded: cvs.some((c) => c.uploaded) }),
    uploadCv: async (category: "stage" | "alternance" | "job", payload: { filename: string; auto_fill_profile: boolean }) => {
      const idx = cvs.findIndex((c) => c.category === category);
      const next: CvVaultSlot = {
        category,
        label: category === "stage" ? "CV Stage" : category === "alternance" ? "CV Alternance" : "CV Job étudiant",
        uploaded: true,
        filename: payload.filename || `CV-Alex-Martin-${category}.pdf`,
        size_bytes: 82000,
        pages: 1,
        text_chars: 1400,
        text_readable: true,
        uploaded_at: new Date().toISOString(),
      };
      if (idx >= 0) cvs[idx] = next;
      return { ok: true, profile_updated: payload.auto_fill_profile, extracted_draft: null, ...next };
    },
    deleteCv: async (category: "stage" | "alternance" | "job") => {
      cvs = cvs.map((c) =>
        c.category === category ? { ...c, uploaded: false, filename: "", size_bytes: 0, pages: 0, text_chars: 0, text_readable: false, uploaded_at: "" } : c,
      );
      return { ok: true, category, removed: true };
    },
    getOfferCopyPrompt: async (id: string) => {
      const o = getOfferOrThrow(id);
      return {
        offer_id: o.id,
        prompt: `Rédige une lettre de motivation sobre (180–220 mots) pour « ${o.title} » chez ${o.company} (${o.city}), strictement basée sur le profil d'${setup.candidate.full_name}.`,
        category: o.contract,
        category_label: o.contract,
        has_uploaded_cv: true,
        resolved_cv_category: "stage",
        resolved_cv_filename: "CV-Alex-Martin-Stage.pdf",
        quick_links: [
          { id: "chatgpt", label: "ChatGPT", url: "https://chatgpt.com/", prefills: false },
          { id: "claude", label: "Claude", url: "https://claude.ai/new", prefills: false },
          { id: "gemini", label: "Gemini", url: "https://gemini.google.com/app", prefills: false },
          { id: "mistral", label: "Le Chat (Mistral)", url: "https://chat.mistral.ai/chat", prefills: false },
        ],
      };
    },
    generateKit: async (id: string) => {
      const o = getOfferOrThrow(id);
      o.has_kit = true;
      if (o.status === "new" || o.status === "shortlist") o.status = "prepared";
      if (!letters[id]) {
        letters[id] = `Objet : Candidature – ${o.title} – ${o.company}\n\nMadame, Monsieur,\n\nJe souhaite rejoindre ${o.company} à ${o.city} pour le poste « ${o.title} ».\n\nCordialement,\n${setup.candidate.full_name}`;
      }
      return { offer_id: id, company: o.company, title: o.title, subject: `Candidature – ${o.title}`, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), has_cv: true, has_letter: true, has_dossier: true, is_current: true };
    },
    getOfferPreview: async (id: string, kind: "cv" | "letter") => ({ ok: false, offer_id: id, kind, template: "a4", pages: 0, data_url: "" }),
    getOfferLetter: async (id: string) => ({ offer_id: id, letter: letters[id] || "", updated_at: letters[id] ? new Date().toISOString() : null, is_customized: Boolean(letters[id]) }),
    updateOfferLetter: async (id: string, _subject: string | null, letter: string) => {
      const o = getOfferOrThrow(id);
      letters[id] = letter;
      o.has_kit = true;
      return { offer_id: id, letter, updated_at: new Date().toISOString(), is_customized: true };
    },
    getInterviewPrep: async (id: string): Promise<InterviewPrepBrief> => {
      const o = getOfferOrThrow(id);
      return {
        offer_id: id,
        company: o.company,
        title: o.title,
        contract: o.contract,
        score: o.score,
        matched_facts: setup.facts,
        gaps_to_address: o.gaps,
        questions_to_prepare: ["Explique comment tu as automatisé 25 VM Linux avec Ansible chez Rhône Cloud Services.", "Comment sécuriser un conteneur Docker en CI/CD ?"],
        checklist: ["Relire la fiche de poste", "Préparer 2 questions pour l'équipe technique"],
        pitch_2min: `Je suis ${setup.candidate.full_name}, étudiant en Master 1 Cyber & Cloud à Lyon, avec une expérience pratique Linux, Ansible et Docker chez Rhône Cloud Services.`,
      };
    },
    listApplications: async (): Promise<ApplicationListResponse> => ({ total: applications.length, applied_today: 0, items: applications, kits: [] }),
    rescoreOffers: async () => ({ ok: true, total_offers: offers.length, updated_offers: offers.length, eligible_offers: offers.length, rejected_offers: 0 }),
    declareManualApplication: async (payload: { offer_id?: string; url?: string; channel: string }) => {
      const offer = payload.offer_id ? offers.find((o) => o.id === payload.offer_id) : undefined;
      if (offer) offer.status = "applied";
      applications = [{
        id: applications.length + 1,
        offer_id: offer?.id || `ext-${Date.now()}`,
        company: offer?.company || "Entreprise externe",
        title: offer?.title || "Candidature déclarée",
        applied_at: new Date().toISOString(),
        channel: payload.channel,
        url: offer?.url || payload.url || "https://example.org",
        evidence: "Ajouté dans la démo",
        proof_kind: "manual",
        proof_reference: payload.channel,
        has_proof: true,
        manual: true,
        status: "applied",
      }, ...applications];
      return { changed: true };
    },
    withdrawManualApplication: async (offerId: string) => {
      applications = applications.filter((a) => a.offer_id !== offerId);
      return { changed: true };
    },
    getSetup: async () => setup,
    updateSetup: async (payload: Record<string, unknown>) => {
      setup = { ...setup, ...payload } as SetupStatusResponse;
      return setup;
    },
    searchCities: async (q: string) => ({
      query: q,
      items: DEMO_CITIES.filter((c) => c.label.toLowerCase().includes(q.toLowerCase().trim())),
    }),
    searchSpontaneous: async (payload: { query: string; city: string }) => {
      const cityLower = (payload.city || "").toLowerCase();
      const items = DEMO_COMPANIES.filter((c) => !cityLower || c.city.toLowerCase().includes(cityLower) || cityLower.includes("lyon"));
      return { total: items.length, commercial_safe: true, items: items.length ? items : DEMO_COMPANIES };
    },
    getSources: async () => ({ commercial_safe: true, items: DEMO_SOURCES }),
    getAiStatus: async () => ({ enabled: false, provider: "none", model: "", configured: false, disable_ai: true }),
    getAiPresets: async () => ({ commercial_safe: true, presets: DEMO_AI_PRESETS }),
    testAiConnection: async () => ({ ok: false, provider: "none", model: "", models: [], detail: "IA directe désactivée sur la démo statique — utilise « Copier l'offre + prompt IA » ou lance en local." }),
    applyBridgeLetter: async (offerId: string, rawReply: string) => {
      const cleaned = rawReply.trim();
      letters[offerId] = cleaned;
      return { offer_id: offerId, subject: "Candidature", letter: cleaned, warnings: [], pdf_ready: false };
    },
    enhanceOfferWithAi: async (offerId: string) => ({ ok: false, offer_id: offerId, subject: "", letter: "", model_used: "", warnings: [], error_code: "demo_static", detail: "Clé IA locale requise — copie le prompt vers ChatGPT/Claude/Gemini ou lance en local." }),
    getRuntimeSettings: async () => settings,
    updateRuntimeSettings: async (payload: RuntimeSettingsUpdateRequest) => {
      settings = { ...settings, ...payload } as RuntimeSettingsResponse;
      return settings;
    },
    getRadarStatus: async () => radarStatus(),
    triggerRadarTick: async () => ({ triggered: false, run_id: null, detail: "Simulation en mémoire (démo statique).", status: radarStatus() }),
    testFranceTravail: async () => ({ ok: true, http_status: 200, sample_count: 3, detail: "Démo statique : API France Travail simulée." }),
    getDiscoveredAts: async () => ({ total_offers_scanned: offers.length, direct_ats_offers: 3, aggregator_offers: 1, breakdown_by_host: { "example.org": 4 }, items: [] }),
    exportRgpdData: async () => ({ exported_at: new Date().toISOString(), mode: "demo_static", setup, offers_count: offers.length }),
    purgeRgpdData: async () => ({ ok: true, removed: [] }),
  };
}
