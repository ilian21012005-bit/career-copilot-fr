"""Instant zero-PII local demo workspace seeder (`career-copilot demo`)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from career_copilot.api.kit_generator import generate_offer_kit
from career_copilot.cv_vault import save_uploaded_cv
from career_copilot.fs_privacy import ensure_private_directory, write_private_text
from career_copilot.interview.storage import generate_deterministic_prep, save_prep
from career_copilot.letters.pdf_render import compile_letter_pdf_typst
from career_copilot.paths import PROFILE_FILENAME, resolve_db_path
from career_copilot.profile import build_example_profile_v2, load_profile, save_profile_payload
from career_copilot.sources.common import ingest_offers
from career_copilot.store import DatabaseHandle, now_iso
from career_copilot.store import applications as applications_store
from career_copilot.store import offers as offers_store

LOGGER = logging.getLogger(__name__)

_DEMO_EXPERIENCES: list[dict[str, Any]] = [
    {
        "company": "Rhône Cloud Services (Fictif)",
        "location": "Lyon",
        "dates": "Mai 2026 – Août 2026",
        "role": "Stagiaire Administrateur Systèmes & Réseaux",
        "tags": ["sysadmin", "devops", "cloud", "linux"],
        "bullets": [
            "Automatisation du déploiement de 12 VM Linux Debian via Ansible et Terraform.",
            "Supervision Prometheus/Grafana et réduction de 35 % des alertes redondantes.",
            "Rédaction de procédures d'exploitation et durcissement SSH/pare-feu UFW.",
        ],
    },
    {
        "company": "Atelier Numérique Campus",
        "location": "Villeurbanne",
        "dates": "Sept. 2025 – Avr. 2026",
        "role": "Tuteur Support Informatique (Temps partiel)",
        "tags": ["support", "sysadmin", "linux"],
        "bullets": [
            "Assistance niveau 1/2 postes Linux et Windows pour 80 étudiants.",
            "Gestion des comptes, sauvegardes locales et diagnostic réseau Wi-Fi/VLAN.",
        ],
    },
]

_DEMO_PROJECTS: list[dict[str, Any]] = [
    {
        "name": "Lab SecOps Homelab",
        "summary": "Déploiement Docker Compose sécurisé avec WireGuard, Wazuh SIEM et CI GitHub Actions.",
        "url": "https://github.com/alex-martin-example/secops-homelab",
        "tags": ["soc", "devops", "docker", "linux"],
    },
    {
        "name": "Audit TLS & DNS Automatisé",
        "summary": "Script Python vérifiant certificats TLS, enregistrements SPF/DMARC et en-têtes HTTP.",
        "url": "https://github.com/alex-martin-example/tls-dns-audit",
        "tags": ["soc", "python", "reseau"],
    },
]


_DEMO_OFFERS_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "id": "demo-stage-devsecops-lyon",
        "url": "https://example.org/offres/stage-devsecops-lyon",
        "title": "Stage DevSecOps & Cloud Linux (H/F)",
        "company": "Helios Infrastructure",
        "city": "Lyon",
        "department": "69",
        "contract": "Stage",
        "salary": "1 100 EUR / mois",
        "description": (
            "Rejoignez notre équipe plateforme à Lyon pour automatiser nos pipelines CI/CD, "
            "conteneuriser des services Python avec Docker et renforcer la sécurité Linux/Kubernetes."
        ),
        "missions": (
            "- Automatiser les déploiements Terraform et Ansible sur environnement Linux\n"
            "- Mettre en place des contrôles de sécurité CI/CD (SAST, scan conteneurs)\n"
            "- Rédiger la documentation d'exploitation et participer aux astreintes binôme"
        ),
        "profile": "Étudiant Bac+4/5 en informatique, cybersécurité ou systèmes & réseaux.",
        "source": "demo",
        "campaign": "stage",
        "target_status": "prepared",
    },
    {
        "id": "demo-alt-soc-paris",
        "url": "https://example.org/offres/alternance-analyste-soc-paris",
        "title": "Alternance Analyste SOC N1/N2 & Détection (H/F)",
        "company": "Bastion Cyber Défense",
        "city": "Paris",
        "department": "75",
        "contract": "Alternance",
        "salary": "Selon grille apprentissage",
        "description": (
            "Au sein du SOC managé, analysez les alertes SIEM, rédigez des règles de corrélation "
            "et automatisez la qualification d'incidents réseau sous Linux et Python."
        ),
        "missions": (
            "- Analyser les alertes de sécurité et investiguer les journaux systèmes\n"
            "- Développer des playbooks d'enrichissement en Python\n"
            "- Documenter les fiches réflexes avec les équipes infrastructure"
        ),
        "profile": "Master 1/2 cybersécurité, rythme 3 semaines entreprise / 1 semaine école.",
        "source": "demo",
        "campaign": "alternance",
        "target_status": "interview",
    },
    {
        "id": "demo-stage-sysadmin-villeurbanne",
        "url": "https://example.org/offres/stage-sysadmin-villeurbanne",
        "title": "Stage Administrateur Systèmes Linux & Réseaux",
        "company": "Métropole Données Services",
        "city": "Villeurbanne",
        "department": "69",
        "contract": "Stage",
        "salary": "950 EUR / mois",
        "description": (
            "Maintenance du parc serveurs Debian, supervision Prometheus, gestion pare-feu et VLAN."
        ),
        "missions": (
            "- Administrer les serveurs Linux Debian et sauvegardes automatisées\n"
            "- Déployer des tableaux de bord Grafana"
        ),
        "profile": "Bac+3/4 systèmes et réseaux, rigueur et esprit d'équipe.",
        "source": "demo",
        "campaign": "stage",
        "target_status": "prepared",
    },
    {
        "id": "demo-alt-devops-lyon",
        "url": "https://example.org/offres/alternance-devops-lyon",
        "title": "Alternance Ingénieur DevOps & Automatisation",
        "company": "Confluence Plateforme",
        "city": "Lyon",
        "department": "69",
        "contract": "Alternance",
        "salary": "1 450 EUR / mois",
        "description": (
            "Conception d'environnements Docker/Kubernetes, Terraform et intégration continue."
        ),
        "missions": "- Industrialiser les déploiements cloud et renforcer l'observabilité",
        "profile": "Étudiant en alternance Bac+4/5, Linux, Python, Git.",
        "source": "demo",
        "campaign": "alternance",
        "target_status": "shortlist",
    },
    {
        "id": "demo-stage-cloud-paris",
        "url": "https://example.org/offres/stage-cloud-observabilite-paris",
        "title": "Stage Ingénierie Cloud & Observabilité",
        "company": "Seine Numérique",
        "city": "Paris",
        "department": "75",
        "contract": "Stage",
        "salary": "1 200 EUR / mois",
        "description": "Automatisation Python, conteneurs Docker et métriques Prometheus.",
        "missions": "- Structurer l'observabilité des microservices et automatiser les tests",
        "profile": "Stage 16 à 24 semaines, autonomie et appétence Linux.",
        "source": "demo",
        "campaign": "stage",
        "target_status": "shortlist",
    },
    {
        "id": "demo-alt-infra-lyon",
        "url": "https://example.org/offres/alternance-infra-securite-lyon",
        "title": "Alternance Technicien Infrastructure & Sécurité",
        "company": "AlpNet Télécom",
        "city": "Lyon",
        "department": "69",
        "contract": "Alternance",
        "salary": "1 300 EUR / mois",
        "description": "Gestion réseaux VLAN, VPN WireGuard, Linux et support N2.",
        "missions": "- Superviser les liens WAN et durcir les passerelles Linux",
        "profile": "Alternance 12 ou 24 mois, permis apprécié.",
        "source": "demo",
        "campaign": "alternance",
        "target_status": "applied",
    },
    {
        "id": "demo-stage-reseau-lyon",
        "url": "https://example.org/offres/stage-reseau-lyon",
        "title": "Stage Exploitation Réseau & Supervision",
        "company": "Observatoire Campus IT",
        "city": "Lyon",
        "department": "69",
        "contract": "Stage",
        "salary": "Gratification légale",
        "description": "Supervision équipements réseau, scripts Python et documentation technique.",
        "missions": "- Cartographier les flux réseau et automatiser les inventaires",
        "profile": "Étudiant réseaux / systèmes.",
        "source": "demo",
        "campaign": "stage",
        "target_status": "new",
    },
    {
        "id": "demo-job-mediatheque-lyon",
        "url": "https://example.org/offres/job-etudiant-accueil-it-lyon",
        "title": "Job étudiant Assistant Médiathèque Numérique (Samedis)",
        "company": "Médiathèque Lumière",
        "city": "Lyon",
        "department": "69",
        "contract": "job_etudiant",
        "salary": "SMIC horaire majoré",
        "description": (
            "Accueil du public le samedi et deux soirs par semaine, aide aux postes informatiques."
        ),
        "missions": "- Accompagner les usagers et veiller au bon état des postes",
        "profile": "Contrat étudiant 10h/semaine compatible cours.",
        "source": "demo",
        "campaign": "job",
        "target_status": "new",
    },
)


def _demo_offers() -> list[dict[str, Any]]:
    today_str = now_iso()[:10]
    return [{**item, "posted_at": today_str} for item in _DEMO_OFFERS_CATALOG]


def seed_demo_workspace(data_dir: Path) -> dict[str, Any]:
    """Populate ``data_dir`` with fictional zero-PII offers, Typst kits, applications, and interview prep."""
    ensure_private_directory(data_dir)
    profile_path = data_dir / PROFILE_FILENAME

    profile_payload = build_example_profile_v2(
        preset_id="it_infra_cyber",
        cities=("lyon", "paris"),
        contracts=("stage", "alternance", "job"),
    )
    profile_payload["candidate"].update(
        {
            "level": "Master 1",
            "school": "Université Exemple Lyon",
            "track": "Cybersécurité, Systèmes & Cloud",
            "period": "2026 – 2027",
            "weeks": 16,
            "alternance_rhythm": "3 semaines entreprise / 1 semaine école",
        }
    )
    profile_payload["facts"] = [
        "Étudiant en Master 1 Cybersécurité, Systèmes & Cloud à Lyon.",
        "Mobile sur les bassins Lyon et Paris.",
        "Approche rigoureuse, documentation claire et autonomie opérationnelle.",
    ]
    profile_payload["preferences"]["min_score"] = 45
    profile_payload["experiences"] = list(_DEMO_EXPERIENCES)
    profile_payload["projects"] = list(_DEMO_PROJECTS)
    save_profile_payload(profile_payload, path=profile_path)
    cfg = load_profile(profile_path)

    db_path = resolve_db_path(data_dir)
    handle = DatabaseHandle(lambda: db_path)
    handle.init()

    offers_list = _demo_offers()
    for item in offers_list:
        ingest_offers(handle, cfg, [item], campaign=str(item["campaign"]))

    # Seed a fictional zero-PII PDF CV in the vault so demo showcases instant CV download/preview
    demo_cv_tmp = data_dir / "_demo_cv_seed.pdf"
    compile_letter_pdf_typst(
        demo_cv_tmp,
        candidate_name="Alex Martin",
        header_lines=[
            "Master 1 Cybersécurité, Systèmes & Cloud | Université Exemple Lyon",
            "Lyon (69) | 06 00 00 00 00 | alex.martin@example.org",
        ],
        recipient="CV Démo (Stage)",
        dateline="Lyon",
        subject="CV Stage — Systèmes Linux, Cloud & Sécurité",
        letter_text=(
            "Stagiaire Administrateur Systèmes & Réseaux — Rhône Cloud Services (Mai – Août 2026) : "
            "automatisation de 12 VM Debian via Ansible et Terraform, supervision Prometheus/Grafana.\n\n"
            "Projets : Lab SecOps Docker/WireGuard/Wazuh, scripts Python d'audit TLS et DNS.\n\n"
            "Compétences : Linux, Docker, Ansible, Terraform, Python, Git, CI/CD, Réseau, Sécurité."
        ),
        signature="Alex Martin",
        trusted_root=data_dir,
    )
    save_uploaded_cv(
        data_dir,
        "stage",
        pdf_bytes=demo_cv_tmp.read_bytes(),
        filename="CV-Alex-Martin-Stage.pdf",
        name="Stage DevSecOps & Cloud",
        auto_fill_profile=False,
    )
    demo_cv_tmp.unlink(missing_ok=True)

    kit_targets = [
        "demo-stage-devsecops-lyon",
        "demo-stage-sysadmin-villeurbanne",
    ]
    kits_generated = 0
    for oid in kit_targets:
        _, summary = generate_offer_kit(handle, data_dir, profile_path, oid)
        if summary.has_cv and summary.has_letter:
            kits_generated += 1

    applications_seeded = 0
    for oid, note in (
        ("demo-alt-infra-lyon", "Dossier envoyé par portail carrière (démo)"),
        ("demo-alt-soc-paris", "Entretien technique planifié cette semaine (démo)"),
    ):
        row = offers_store.get(handle, oid)
        if row is not None and applications_store.add_application(
            handle,
            oid,
            str(row["company"]),
            str(row["title"]),
            "manual",
            evidence=note,
            proof_kind="authenticated_receipt",
            proof_reference=f"demo-receipt-{oid}",
        ):
            applications_seeded += 1

    for item in offers_list:
        offers_store.set_status(handle, str(item["id"]), str(item["target_status"]))

    interview_row = offers_store.get(handle, "demo-alt-soc-paris")
    if interview_row is not None:
        brief = generate_deterministic_prep(
            {
                "url": str(interview_row["url"]),
                "title": str(interview_row["title"]),
                "company": str(interview_row["company"]),
                "city": str(interview_row["city"]),
                "description": str(interview_row["description"]),
                "campaign": "alternance",
            },
            lambda: cfg,
        )
        save_prep(
            str(interview_row["url"]),
            brief,
            data_dir / "interviews",
            ensure_private_directory=lambda p: ensure_private_directory(p, trusted_root=data_dir),
            write_private_text=lambda p, txt: write_private_text(p, txt, trusted_root=data_dir),
        )

    return {
        "ok": True,
        "data_dir": str(data_dir),
        "profile_name": str(cfg.candidate.get("name") or "Alex Martin"),
        "offers_seeded": len(offers_list),
        "kits_generated": kits_generated,
        "applications_seeded": applications_seeded,
    }


__all__ = ["seed_demo_workspace"]
