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

function enforceDemoDefaults(list: CvVaultSlot[], preferredId?: string): CvVaultSlot[] {
  const out = list.map((c) => ({ ...c }));
  for (const cat of ["stage", "alternance", "job"] as const) {
    const group = out.filter((c) => c.category === cat);
    if (!group.length) continue;
    const chosen =
      (preferredId ? group.find((c) => c.id === preferredId) : undefined) ||
      group.find((c) => c.is_default) ||
      group[0];
    for (const c of group) c.is_default = c === chosen;
  }
  return out;
}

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
    listRuns: async (_limit = 5) => ({ runs: [] }),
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
      if (params.eligible) {
        filtered = filtered.filter(
          (o) =>
            o.status !== "ignored" &&
            o.status !== "rejected" &&
            o.location_status === "in_zone" &&
            o.score > 20,
        );
      }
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
    listCvs: async () => ({ items: cvs, any_uploaded: cvs.length > 0, max_items: 20 }),
    createCv: async (payload: {
      category: "stage" | "alternance" | "job";
      name?: string;
      is_default?: boolean;
      filename: string;
      auto_fill_profile: boolean;
    }) => {
      if (cvs.length >= 20) throw new Error("Limite atteinte (20 CV maximum dans le coffre).");
      const id = `demo-cv-${Date.now()}`;
      const label = payload.category === "stage" ? "CV Stage" : payload.category === "alternance" ? "CV Alternance" : "CV Job étudiant";
      const next: CvVaultSlot = {
        id,
        category: payload.category,
        label,
        name: (payload.name || payload.filename.replace(/\.pdf$/i, "") || label).slice(0, 80),
        is_default: Boolean(payload.is_default),
        uploaded: true,
        filename: payload.filename || `CV-Alex-Martin-${payload.category}.pdf`,
        size_bytes: 82000,
        pages: 1,
        text_chars: 1400,
        text_readable: true,
        uploaded_at: new Date().toISOString(),
      };
      cvs = enforceDemoDefaults([...cvs, next], payload.is_default ? id : undefined);
      const saved = cvs.find((c) => c.id === id)!;
      return { ok: true, profile_updated: payload.auto_fill_profile, extracted_draft: null, ...saved };
    },
    updateCv: async (
      cvId: string,
      payload: { name?: string; category?: "stage" | "alternance" | "job"; is_default?: boolean },
    ) => {
      const target = cvs.find((c) => c.id === cvId);
      if (!target) throw new Error("CV introuvable.");
      const nextCat = payload.category || target.category;
      const nextLabel = nextCat === "stage" ? "CV Stage" : nextCat === "alternance" ? "CV Alternance" : "CV Job étudiant";
      const nextDefault =
        payload.is_default !== undefined
          ? payload.is_default
          : nextCat !== target.category
            ? false
            : target.is_default;
      const updatedList = cvs.map((c) =>
        c.id === cvId
          ? {
              ...c,
              category: nextCat,
              label: nextLabel,
              name: payload.name !== undefined ? payload.name.trim() || c.name : c.name,
              is_default: nextDefault,
            }
          : c,
      );
      cvs = enforceDemoDefaults(updatedList, payload.is_default ? cvId : undefined);
      return cvs.find((c) => c.id === cvId)!;
    },
    deleteCvById: async (cvId: string) => {
      const target = cvs.find((c) => c.id === cvId);
      cvs = enforceDemoDefaults(cvs.filter((c) => c.id !== cvId));
      return { ok: true, id: cvId, category: target?.category || "", removed: Boolean(target) };
    },
    getCvPreview: async (_cvId: string) => {
      throw new Error("Aperçu PNG disponible dans l'application locale (mode démo statique).");
    },
    uploadCv: async (category: "stage" | "alternance" | "job", payload: { filename: string; name?: string; auto_fill_profile: boolean }) => {
      const label = category === "stage" ? "CV Stage" : category === "alternance" ? "CV Alternance" : "CV Job étudiant";
      const existing = cvs.find((c) => c.category === category && c.is_default);
      const id = existing?.id || `demo-cv-${Date.now()}`;
      const next: CvVaultSlot = {
        id,
        category,
        label,
        name: (payload.name || existing?.name || label).slice(0, 80),
        is_default: true,
        uploaded: true,
        filename: payload.filename || `CV-Alex-Martin-${category}.pdf`,
        size_bytes: 82000,
        pages: 1,
        text_chars: 1400,
        text_readable: true,
        uploaded_at: new Date().toISOString(),
      };
      cvs = enforceDemoDefaults(
        existing ? cvs.map((c) => (c.id === existing.id ? next : c)) : [...cvs, next],
        id,
      );
      const saved = cvs.find((c) => c.id === id)!;
      return { ok: true, profile_updated: payload.auto_fill_profile, extracted_draft: null, ...saved };
    },
    deleteCv: async (category: "stage" | "alternance" | "job") => {
      const target = cvs.find((c) => c.category === category && c.is_default);
      cvs = target ? enforceDemoDefaults(cvs.filter((c) => c.id !== target.id)) : cvs;
      return { ok: true, category, removed: Boolean(target) };
    },
    getOfferCopyPrompt: async (id: string, cvId?: string) => {
      const o = getOfferOrThrow(id);
      const cat = o.contract === "job_etudiant" ? "job" : o.contract === "alternance" ? "alternance" : "stage";
      const pool = cvs.filter((c) => c.category === cat);
      const chosen =
        (cvId ? cvs.find((c) => c.id === cvId) : undefined) ||
        pool.find((c) => o.title.toLowerCase().includes("soc") && c.name.toLowerCase().includes("soc")) ||
        pool.find((c) => c.is_default) ||
        cvs[0];
      return {
        offer_id: o.id,
        prompt: `Rédige une lettre de motivation sobre (180–220 mots) pour « ${o.title} » chez ${o.company} (${o.city}), strictement basée sur le profil d'${setup.candidate.full_name}.`,
        category: cat,
        category_label: cat === "job" ? "Job étudiant" : cat === "alternance" ? "Alternance" : "Stage",
        has_uploaded_cv: Boolean(chosen),
        resolved_cv_id: chosen?.id || "",
        resolved_cv_name: chosen?.name || "",
        resolved_cv_category: chosen?.category || "",
        resolved_cv_filename: chosen?.filename || "",
        quick_links: [
          { id: "chatgpt", label: "ChatGPT", url: "https://chatgpt.com/", prefills: false },
          { id: "claude", label: "Claude", url: "https://claude.ai/new", prefills: false },
          { id: "gemini", label: "Gemini", url: "https://gemini.google.com/app", prefills: false },
          { id: "mistral", label: "Le Chat (Mistral)", url: "https://chat.mistral.ai/chat", prefills: false },
        ],
      };
    },
    generateKit: async (id: string, _allowAi?: boolean, _cvId?: string) => {
      const o = getOfferOrThrow(id);
      o.has_kit = true;
      if (o.status === "new" || o.status === "shortlist") o.status = "prepared";
      if (!letters[id]) {
        letters[id] = `Objet : Candidature – ${o.title} – ${o.company}\n\nMadame, Monsieur,\n\nJe souhaite rejoindre ${o.company} à ${o.city} pour le poste « ${o.title} ».\n\nCordialement,\n${setup.candidate.full_name}`;
      }
      return { offer_id: id, company: o.company, title: o.title, subject: `Candidature – ${o.title}`, created_at: new Date().toISOString(), updated_at: new Date().toISOString(), has_cv: true, has_letter: true, has_dossier: true, is_current: true };
    },
    getOfferPreview: async (_id: string, _kind: "cv" | "letter", _cat?: string, _sig?: AbortSignal, _cvId?: string) => {
      throw new Error("Aperçu PNG disponible dans l'application locale (mode démo statique).");
    },
    getOfferLetter: async (id: string) => ({ offer_id: id, letter: letters[id] || "", updated_at: letters[id] ? new Date().toISOString() : null, is_customized: Boolean(letters[id]) }),
    updateOfferLetter: async (id: string, _subject: string | null, letter: string, _cvId?: string) => {
      const o = getOfferOrThrow(id);
      letters[id] = letter;
      o.has_kit = true;
      return { offer_id: id, letter, updated_at: new Date().toISOString(), is_customized: true, pdf_ready: true };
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
    searchRome: async (q: string) => ({
      query: q,
      items: [
        { code_rome: "K1903", label: "Juriste", title: "Juriste", domain: "Services à la personne et à la collectivité", score: 0.95 },
        { code_rome: "J1506", label: "Infirmier / Infirmière en soins généraux (IDE)", title: "Infirmier en soins généraux", domain: "Santé", score: 0.92 },
        { code_rome: "G1703", label: "Réceptionniste", title: "Réceptionniste", domain: "Hôtellerie-Restauration", score: 0.9 },
      ].filter((r) => !q.trim() || `${r.code_rome} ${r.label} ${r.title}`.toLowerCase().includes(q.toLowerCase().trim())),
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
    applyBridgeLetter: async (offerId: string, rawReply: string, _compilePdf = false, _cvId?: string) => {
      const cleaned = rawReply.trim();
      letters[offerId] = cleaned;
      return { offer_id: offerId, subject: "Candidature", letter: cleaned, warnings: [], pdf_ready: false };
    },
    enhanceOfferWithAi: async (offerId: string, _cvId?: string) => ({ ok: false, offer_id: offerId, subject: "", letter: "", model_used: "", warnings: [], error_code: "demo_static", detail: "Clé IA locale requise — copie le prompt vers ChatGPT/Claude/Gemini ou lance en local." }),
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
