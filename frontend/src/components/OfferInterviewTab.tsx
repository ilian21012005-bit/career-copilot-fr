import { useState } from "react";
import { Check, Copy, MessageSquare, Sparkles } from "lucide-react";
import type { InterviewPrepBrief, InterviewQuestionItem } from "../lib/types";
import { Button } from "./UiPrimitives";

function QuestionList({
  title,
  items,
  prefix,
}: {
  title: string;
  items: InterviewQuestionItem[];
  prefix: string;
}) {
  if (items.length === 0) return null;
  return (
    <div className="space-y-1.5">
      <h3 className="font-semibold text-ink">{title}</h3>
      <div className="space-y-1.5">
        {items.map((item, idx) => {
          const q = item.question || item.title || item.topic || "";
          const hint = item.answer || item.answer_hint || item.hint || item.angle || "";
          const keyProj = (item.key_project || "").trim();
          const pitfall = (item.pitfall || "").trim();
          if (!q) return null;
          return (
            <details
              key={`${prefix}-${idx}`}
              className="rounded border border-hairline bg-canvas px-3 py-2"
            >
              <summary className="cursor-pointer font-medium text-ink">{q}</summary>
              {hint ? <p className="mt-1.5 text-xs leading-relaxed text-ink-secondary">{hint}</p> : null}
              {keyProj ? (
                <p className="mt-1 text-xs text-ink-muted">
                  <span className="font-medium text-ink-secondary">Appui profil :</span> {keyProj}
                </p>
              ) : null}
              {pitfall ? (
                <p className="mt-1 text-xs text-warn">
                  <span className="font-medium">Piège à éviter :</span> {pitfall}
                </p>
              ) : null}
            </details>
          );
        })}
      </div>
    </div>
  );
}

export function OfferInterviewTab({
  interview,
  loading = false,
}: {
  interview: InterviewPrepBrief | null;
  loading?: boolean;
}) {
  const [copiedPitch, setCopiedPitch] = useState(false);

  if (loading) {
    return (
      <p className="text-sm text-ink-secondary">Préparation du brief entretien…</p>
    );
  }

  if (!interview) {
    return (
      <p className="text-sm text-ink-secondary">
        Brief entretien indisponible pour cette offre.
      </p>
    );
  }

  const pitch = (interview.pitch_2min || "").trim();
  const recruiterQuestions =
    interview.questions_for_recruiter && interview.questions_for_recruiter.length > 0
      ? interview.questions_for_recruiter
      : interview.questions_to_prepare;

  const handleCopyPitch = async () => {
    if (!pitch) return;
    try {
      await navigator.clipboard.writeText(pitch);
      setCopiedPitch(true);
      window.setTimeout(() => setCopiedPitch(false), 2000);
    } catch {
      setCopiedPitch(false);
    }
  };

  return (
    <div className="space-y-4 text-sm">
      {pitch ? (
        <div className="rounded-md border border-hairline bg-canvas p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 font-semibold text-ink">
              <Sparkles className="h-4 w-4 text-editorial" />
              Pitch 2 minutes (100 % factuel)
            </span>
            <Button type="button" variant="ghost" size="sm" onClick={() => void handleCopyPitch()}>
              {copiedPitch ? <Check className="h-3.5 w-3.5 text-ok" /> : <Copy className="h-3.5 w-3.5" />}
              {copiedPitch ? "Copié" : "Copier"}
            </Button>
          </div>
          <p className="whitespace-pre-line text-xs leading-relaxed text-ink-secondary">{pitch}</p>
        </div>
      ) : null}

      {interview.matched_facts.length > 0 ? (
        <div className="rounded-md border border-hairline bg-canvas p-4">
          <div className="flex items-center gap-2 font-semibold text-ink">
            <MessageSquare className="h-4 w-4 text-editorial" />
            Faits du profil à mettre en avant
          </div>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-ink-secondary">
            {interview.matched_facts.map((f, idx) => (
              <li key={idx}>{f}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {interview.gaps_to_address.length > 0 ? (
        <div className="rounded-md border border-hairline bg-canvas p-4">
          <h3 className="font-semibold text-warn">Points à anticiper</h3>
          <ul className="mt-2 list-disc space-y-1 pl-4 text-ink-secondary">
            {interview.gaps_to_address.map((g, idx) => (
              <li key={idx}>{g}</li>
            ))}
          </ul>
        </div>
      ) : null}

      <QuestionList
        title="Questions techniques ciblées"
        items={interview.technical_questions || []}
        prefix="tech"
      />
      <QuestionList
        title="Questions RH & motivation"
        items={interview.rh_questions || []}
        prefix="rh"
      />

      <div>
        <h3 className="font-semibold text-ink">Questions à poser au recruteur</h3>
        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-ink-secondary">
          {recruiterQuestions.map((q, idx) => (
            <li key={idx}>{q}</li>
          ))}
        </ul>
      </div>
      <div>
        <h3 className="font-semibold text-ink">Checklist entretien</h3>
        <ul className="mt-1.5 list-disc space-y-1 pl-4 text-ink-secondary">
          {interview.checklist.map((c, idx) => (
            <li key={idx}>{c}</li>
          ))}
        </ul>
      </div>
    </div>
  );
}
