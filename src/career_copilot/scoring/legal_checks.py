"""Neutral, legally grounded French 2026 statutory checklists for offer evaluation."""

from __future__ import annotations

from typing import Any

from career_copilot.scoring.models import offer_blob
from career_copilot.scoring.text import has

_UNPAID_STAGE_MARKERS: tuple[str, ...] = (
    "non remunere",
    "non-remunere",
    "non gratifie",
    "non-gratifie",
    "sans gratification",
    "stage benevole",
    "non indemnise",
)

_ALT_DELEGATED_OR_FEE_MARKERS: tuple[str, ...] = (
    "frais d'inscription",
    "frais de scolarite",
    "frais pedagogiques a la charge",
    "entreprise partenaire confidentielle",
    "notre ecole partenaire",
    "integrer notre ecole",
    "rejoindre notre ecole",
    "pour l'un de nos partenaires",
    "pour le compte d'une entreprise partenaire",
)

_GIG_STATUS_MARKERS: tuple[str, ...] = (
    "auto-entrepreneur",
    "auto entrepreneur",
    "micro-entreprise",
    "micro entreprise",
    "micro-entrepreneur",
    "statut independant",
)


def statutory_offer_notes(
    offer: Any,
    *,
    campaign: str,
    duration_lo_weeks: int | None = None,
    duration_hi_weeks: int | None = None,
) -> list[str]:
    """Return neutral French statutory vigilance notes without accusing named entities."""
    blob = offer_blob(offer)
    notes: list[str] = []

    if campaign == "stage":
        # Code de l'éducation Art. L124-6: mandatory gratification only strictly > 2 months (308h / ~8 wks)
        if (
            duration_lo_weeks is not None
            and duration_lo_weeks > 8
            and any(has(blob, marker) for marker in _UNPAID_STAGE_MARKERS)
        ):
            notes.append(
                "stage > 2 mois (308 h) : gratification minimale légale obligatoire "
                "(4,50 €/h en 2026, Art. L124-6)"
            )
        if duration_lo_weeks is not None and duration_lo_weeks > 26:
            notes.append(
                "durée annoncée supérieure au plafond légal de stage "
                "(6 mois / 924 h par année d'enseignement)"
            )
        elif (
            duration_hi_weeks is not None
            and duration_hi_weeks > 26
            and (duration_lo_weeks is None or duration_lo_weeks <= 26)
        ):
            notes.append(
                "fourchette haute supérieure au plafond légal de stage "
                "(6 mois / 924 h max par année d'enseignement)"
            )

    elif campaign == "alternance" and any(
        has(blob, marker) for marker in _ALT_DELEGATED_OR_FEE_MARKERS
    ):
        notes.append(
            "vérifier l'employeur réel et la gratuité totale de l'apprentissage "
            "(0 € pour l'apprenti, Art. L6211-1 ; vérifier Qualiopi/RNCP)"
        )

    elif campaign == "job" and any(has(blob, marker) for marker in _GIG_STATUS_MARKERS):
        notes.append(
            "statut indépendant / micro-entreprise mentionné "
            "(vérifier couverture sociale et compatibilité)"
        )

    return notes
