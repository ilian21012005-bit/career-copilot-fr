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
              <strong>Profil & Sources</strong> : importe ton CV PDF ou ajuste tes villes cibles
              (base hors-ligne de 34 969 communes) et tes contrats souhaités.
            </li>
            <li>
              <strong>Offres</strong> : trie tes meilleures annonces au clavier ou à la souris,
              retiens celles qui te plaisent et postule directement sur le site du recruteur.
            </li>
            <li>
              <strong>Prospection PME & Dossier ATS</strong> : repère des PME actives autour de toi
              et génère un CV Typst 1 page + lettre factuelle.
            </li>
            <li>
              <strong>Suivi & Relances</strong> : déclare tes envois, suis tes entretiens et copie
              tes relances à J+7 en 1 clic.
            </li>
          </ol>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <BookOpen className="h-4 w-4 text-editorial" />
            2. Stage, Alternance, Job étudiant : indépendants ou ensemble
          </div>
          <p>
            Dans <strong>Profil & Sources → Ma recherche</strong>, active une seule filière (
            <em>Stage seul</em>, <em>Alternance seule</em>, <em>Job étudiant seul</em>) ou
            combine-les. Les contrats non cochés sont automatiquement écartés du tri.
          </p>
          <p>
            Le <strong>Job étudiant</strong> dispose de ses propres zones géographiques (ex : 10–15 km
            du campus) et contraintes horaires (temps partiel, sans dimanche, plafond d&apos;heures),
            indépendantes de ta mobilité <strong>Stage / Alternance</strong>.
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <FolderLock className="h-4 w-4 text-editorial" />
            3. Espace Démo vs Espace Personnel
          </div>
          <p>
            <span className="font-mono text-ink">career-copilot demo</span> crée un bac à sable
            fictif (Alex Martin, 8 offres, 2 dossiers PDF) idéal pour tester sans risque.
          </p>
          <p>
            <span className="font-mono text-ink">career-copilot serve --open</span> lit ton espace
            privé réel (fichiers locaux jamais envoyés sur un serveur tiers).
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <Globe className="h-4 w-4 text-editorial" />
            4. Sources officielles & clés optionnelles
          </div>
          <p>
            Les flux directs (SmartRecruiters, Greenhouse, Ashby, Lever, Teamtailor, Choisir le
            service public, DINUM SIRENE) fonctionnent sans inscription. Tu peux activer en plus{" "}
            <strong>France Travail Offres v2</strong> depuis l&apos;interface (onglet{" "}
            <em>Sources, Radar & Données</em>), et en option <strong>La Bonne Alternance v3</strong>{" "}
            avec une clé gratuite <span className="font-mono">LBA_API_KEY</span>.
          </p>
        </section>

        <section className="rounded-md border border-hairline bg-canvas p-3.5 space-y-1.5">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <Cpu className="h-4 w-4 text-editorial" />
            5. Pourquoi l&apos;IA est désactivée par défaut ?
          </div>
          <p>
            Par défaut, 100 % des scores, CV Typst et lettres sont déterministes et garantis sans
            invention de faits. Tu peux activer Ollama en local ou un fournisseur compatible depuis{" "}
            <strong>Profil & Sources → Sources, Radar & Données</strong>.
          </p>
        </section>
      </div>
    </ModalShell>
  );
}
