import { BookOpen, Cpu, FolderLock, Globe } from "lucide-react";
import { ModalShell } from "./UiPrimitives";

export function GuideModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  return (
    <ModalShell open={open} title="Guide rapide — Career Copilot FR" onClose={onClose}>
      <div className="max-h-[72vh] space-y-4 overflow-y-auto pr-1 text-xs leading-relaxed text-ink-secondary">
        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <BookOpen className="h-4 w-4 text-editorial" />
            1. Le fonctionnement en 4 étapes
          </div>
          <ol className="list-decimal space-y-1 pl-4">
            <li>
              <strong>Mon profil</strong> : dépose ton CV PDF (Stage, Alternance ou Job) — tes
              coordonnées et compétences se pré-remplissent automatiquement — puis choisis tes
              contrats et tes villes cibles.
            </li>
            <li>
              <strong>Offres</strong> : trie tes meilleures annonces, copie l&apos;offre + prompt
              vers ton IA habituelle ou génère ta lettre PDF 1 page, puis postule chez le recruteur.
            </li>
            <li>
              <strong>Prospection PME</strong> : repère des entreprises locales actives autour de
              toi pour envoyer des candidatures spontanées ciblées.
            </li>
            <li>
              <strong>Suivi & Relances</strong> : déclare tes envois, prépare tes entretiens et
              copie tes relances à J+7 en 1 clic.
            </li>
          </ol>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <BookOpen className="h-4 w-4 text-editorial" />
            2. Stage, Alternance, Job étudiant : indépendants ou ensemble
          </div>
          <p>
            Dans <strong>Mon profil</strong>, coche uniquement les contrats qui t&apos;intéressent.
            Les contrats non cochés sont automatiquement écartés du tri.
          </p>
          <p>
            Si tu coches <strong>Job étudiant</strong>, tu peux régler un rayon plus court autour de
            ton campus et tes disponibilités (temps partiel, sans dimanche, heures max/semaine).
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <FolderLock className="h-4 w-4 text-editorial" />
            3. Espace Démo vs Espace Personnel
          </div>
          <p>
            <span className="font-mono text-ink">career-copilot demo</span> crée un bac à sable
            fictif (Alex Martin, 8 offres, CV démo et lettres PDF) idéal pour tester sans risque.
          </p>
          <p>
            <span className="font-mono text-ink">career-copilot start</span> lance ton espace privé
            réel (tout reste sur ton ordinateur, rien n&apos;est envoyé à un serveur tiers).
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <Globe className="h-4 w-4 text-editorial" />
            4. Sources officielles & clés optionnelles
          </div>
          <p>
            Les flux directs (SmartRecruiters, Greenhouse, Ashby, Lever, Teamtailor, Recruitee,
            Choisir le service public, annuaire officiel SIRENE) fonctionnent gratuitement sans
            inscription. Tu peux ajouter <strong>France Travail</strong> dans{" "}
            <strong>Mon profil → Réglages avancés</strong>.
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <Cpu className="h-4 w-4 text-editorial" />
            5. IA gratuite ou optionnelle
          </div>
          <p>
            Par défaut, l&apos;app fonctionne à 100 % sans clé API : tu peux copier chaque offre en
            1 clic vers ChatGPT/Claude/Gemini avec ton CV PDF, ou générer une lettre PDF locale
            factuelle. Tu peux aussi connecter une IA directe dans{" "}
            <strong>Mon profil → Réglages avancés</strong>.
          </p>
        </section>
      </div>
    </ModalShell>
  );
}
