"""Standalone console entrypoint (`career-copilot`) for migrations, discovery, health, and serve."""

from __future__ import annotations

import argparse
import io
import json
import os
import sqlite3
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from career_copilot import __version__
from career_copilot.api.app import FASTAPI_AVAILABLE, run_server
from career_copilot.api.runs_service import ApiServiceError
from career_copilot.api.service import CareerApiService
from career_copilot.daemon import main as run_standalone_daemon
from career_copilot.db.data_migration import migrate_data_directory
from career_copilot.db.migrations import ensure_migrated
from career_copilot.demo import seed_demo_workspace
from career_copilot.fs_privacy import ensure_private_directory
from career_copilot.paths import PROFILE_FILENAME, default_data_dir, resolve_db_path
from career_copilot.profile import build_example_profile_v2, save_profile_payload
from career_copilot.scoring.rescore import rescore_stored_offers
from career_copilot.sources.catalog import run_discovery_scan
from career_copilot.store import offers as offers_store


def _add_runtime_subparsers(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    serve_cmd = sub.add_parser("serve", help="Démarrer l'API FastAPI/Uvicorn sur 127.0.0.1:8765.")
    serve_cmd.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port HTTP local (défaut : 8765).",
    )
    serve_cmd.add_argument(
        "--open",
        action="store_true",
        help="Ouvrir le navigateur avec un code d'amorçage éphémère à usage unique.",
    )

    start_cmd = sub.add_parser(
        "start",
        help="Raccourci 1-clic : démarrer l'app web + radar continu et ouvrir le navigateur.",
    )
    start_cmd.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port HTTP local (défaut : 8765 avec bascule auto si occupé).",
    )
    start_cmd.add_argument(
        "--no-open",
        action="store_true",
        help="Ne pas ouvrir automatiquement le navigateur.",
    )

    demo_cmd = sub.add_parser(
        "demo",
        help="Initialiser un espace de démonstration zero-PII (offres + CV démo + lettres PDF) et lancer le serveur.",
    )
    demo_cmd.add_argument(
        "--data-dir",
        dest="demo_data_dir",
        type=Path,
        default=None,
        help="Répertoire cible pour le bac à sable démo.",
    )
    demo_cmd.add_argument(
        "--port",
        type=int,
        default=None,
        help="Port HTTP local (défaut : 8765 avec bascule auto si occupé).",
    )
    demo_cmd.add_argument(
        "--no-open",
        action="store_true",
        help="Ne pas ouvrir automatiquement le navigateur.",
    )
    demo_cmd.add_argument(
        "--seed-only",
        action="store_true",
        help="Créer l'espace de démonstration et afficher le résumé JSON sans démarrer le serveur.",
    )

    daemon_cmd = sub.add_parser("daemon", help="Démarrer le daemon planifié standalone.")
    daemon_cmd.add_argument(
        "--prepare-kits",
        dest="prepare_kits",
        action="store_true",
        help="Pré-générer les dossiers PDF lors des cycles planifiés (zéro envoi automatique).",
    )
    daemon_cmd.add_argument(
        "--time",
        default=None,
        help="Créneau(x) quotidien(s) HH:MM ou HH:MM,HH:MM,...",
    )
    daemon_cmd.add_argument(
        "--skip-initial",
        action="store_true",
        help="Ne pas exécuter de cycle immédiat au démarrage.",
    )
    daemon_cmd.add_argument(
        "--once",
        action="store_true",
        help="Exécuter un cycle standalone unique puis quitter.",
    )
    daemon_cmd.add_argument(
        "--every-minutes",
        type=int,
        default=0,
        help="Mode radar continu : scanner toutes les N minutes (ex. 30).",
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="career-copilot",
        description="CLI standalone Career Copilot FR (SQLite WAL, profil v2, API FastAPI).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Répertoire de données local (défaut : CAREER_COPILOT_DATA_DIR ou XDG data).",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("migrate", help="Appliquer les migrations SQLite WAL (PRAGMA user_version).")

    migrate_data_cmd = sub.add_parser(
        "migrate-data",
        help="Migrer proprement un ancien dossier (WAL checkpoint + permissions 0600).",
    )
    migrate_data_cmd.add_argument(
        "--from-dir", type=Path, required=True, help="Ancien dossier source."
    )
    migrate_data_cmd.add_argument("--to-dir", type=Path, default=None, help="Destination cible.")

    health_cmd = sub.add_parser(
        "health", help="Afficher l'état JSON local (WAL, version schéma, profil)."
    )
    health_cmd.add_argument("--json", action="store_true", help="Sortie JSON explicite.")

    quality_cmd = sub.add_parser("quality", help="Afficher l'audit qualité lecture seule (JSON).")
    quality_cmd.add_argument("--json", action="store_true", help="Sortie JSON explicite.")

    init_cmd = sub.add_parser("init-example", help="Créer un profil v2 fictif zero-PII (0600).")
    init_cmd.add_argument("--preset", default=None, help="Identifiant de preset métier.")

    discover_cmd = sub.add_parser("discover", help="Exécuter une collecte multi-sources légale.")
    discover_cmd.add_argument(
        "--commercial-safe",
        action="store_true",
        help="Activer le mode commercial strict (désactive LBA).",
    )
    discover_cmd.add_argument(
        "--prepare-kits",
        action="store_true",
        help="Générer aussi les dossiers CV + lettre pour les offres éligibles.",
    )
    discover_cmd.add_argument("--json", action="store_true", help="Sortie JSON explicite.")

    rescore_cmd = sub.add_parser(
        "rescore",
        help="Recalculer les scores de toutes les offres stockées selon le profil actif.",
    )
    rescore_cmd.add_argument("--json", action="store_true", help="Sortie JSON explicite.")

    _add_runtime_subparsers(sub)
    return parser


def _resolve_data_dir(cli_data_dir: Path | None) -> Path:
    if cli_data_dir is not None:
        return cli_data_dir.expanduser()
    return default_data_dir()


def _run_daemon(args: argparse.Namespace) -> int:
    forward_args: list[str] = []
    if getattr(args, "prepare_kits", False):
        forward_args.append("--prepare-kits")
    if args.time:
        forward_args.extend(["--time", str(args.time)])
    if args.skip_initial:
        forward_args.append("--skip-initial")
    if getattr(args, "once", False):
        forward_args.append("--once")
    if int(getattr(args, "every_minutes", 0) or 0) > 0:
        forward_args.extend(["--every-minutes", str(int(args.every_minutes))])
    forward_args.extend(["--data-dir", str(_resolve_data_dir(args.data_dir))])
    return run_standalone_daemon(forward_args)


def _run_discover(
    data_dir: Path,
    *,
    commercial_safe: bool = False,
    prepare_kits: bool = False,
) -> dict[str, Any]:
    service = CareerApiService(data_dir=data_dir)
    scan = run_discovery_scan(
        service.handle,
        profile_path=service.profile_file,
        commercial_safe=True if commercial_safe else None,
    )
    prepared = 0
    if prepare_kits:
        from career_copilot.runtime_settings import load_runtime_settings

        allow_ai = bool(load_runtime_settings(service.data_dir).get("ai_on_radar", False))
        cfg = service._profile()
        if cfg.configured:
            eligible = offers_store.list_offers(
                service.handle,
                eligible=True,
                min_score=cfg.min_score,
                limit=cfg.daily_target,
            )
            for row in eligible:
                if row["status"] in ("new", "shortlist"):
                    try:
                        service.generate_offer_kit(str(row["id"]), allow_ai=allow_ai)
                        prepared += 1
                    except (ApiServiceError, OSError, ValueError, RuntimeError, sqlite3.Error):
                        pass
    return {
        **scan,
        "kits_generated": prepared,
        "summary": (
            f"Collecte terminée : {scan['added_offers']} offre(s) ajoutée(s), "
            f"{prepared} dossier(s) généré(s)"
        ),
    }


def _configure_win_stdio() -> None:
    if sys.platform != "win32":
        return
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8", errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    _configure_win_stdio()
    args = _build_parser().parse_args(argv)
    if args.command == "daemon":
        return _run_daemon(args)

    data_dir = _resolve_data_dir(args.data_dir)

    if args.command == "migrate":
        version = ensure_migrated(resolve_db_path(data_dir))
        print(json.dumps({"ok": True, "schema_version": version}, ensure_ascii=False))
        return 0

    if args.command == "migrate-data":
        target_dir = args.to_dir.expanduser() if args.to_dir is not None else data_dir
        report = migrate_data_directory(args.from_dir, target_dir)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    if args.command == "health":
        service = CareerApiService(data_dir=data_dir)
        health = service.healthz()
        payload = health.model_dump()
        payload["fastapi_available"] = FASTAPI_AVAILABLE
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 1 if health.status == "error" else 0

    if args.command == "quality":
        service = CareerApiService(data_dir=data_dir)
        quality = service.quality_summary()
        print(json.dumps(quality.model_dump(), ensure_ascii=False, indent=2))
        return 1 if any(issue.severity == "critical" for issue in quality.issues) else 0

    if args.command == "init-example":
        example = build_example_profile_v2(preset_id=args.preset)
        cfg = save_profile_payload(example, path=data_dir / PROFILE_FILENAME)
        print(
            json.dumps(
                {
                    "ok": True,
                    "profile_file": str(cfg.profile_file),
                    "preset": cfg.preset_id,
                    "contracts": list(cfg.contracts),
                },
                ensure_ascii=False,
            )
        )
        return 0

    if args.command == "discover":
        res = _run_discover(
            data_dir,
            commercial_safe=bool(args.commercial_safe),
            prepare_kits=bool(args.prepare_kits),
        )
        print(json.dumps(res, ensure_ascii=False, indent=2 if not args.json else None))
        return 0

    if args.command == "rescore":
        service = CareerApiService(data_dir=data_dir)
        stats = rescore_stored_offers(service.handle, profile_path=service.profile_file)
        print(
            json.dumps(
                {"ok": True, **stats},
                ensure_ascii=False,
                indent=2 if not args.json else None,
            )
        )
        return 0

    if args.command == "serve":
        if args.port is not None:
            run_server(data_dir=data_dir, open_browser=bool(args.open), port=args.port)
        else:
            run_server(data_dir=data_dir, open_browser=bool(args.open))
        return 0

    if args.command == "start":
        run_server(
            data_dir=data_dir,
            open_browser=not bool(args.no_open),
            port=args.port,
            auto_port=args.port is None,
        )
        return 0

    if args.command == "demo":
        chosen_dir = args.demo_data_dir if args.demo_data_dir is not None else args.data_dir
        target_dir = (
            chosen_dir.expanduser()
            if chosen_dir is not None
            else Path(tempfile.mkdtemp(prefix="career-copilot-demo-"))
        )
        ensure_private_directory(target_dir)
        summary = seed_demo_workspace(target_dir)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        if args.seed_only:
            return 0
        os.environ["CAREER_COPILOT_DATA_DIR"] = str(target_dir)
        run_server(
            data_dir=target_dir,
            open_browser=not bool(args.no_open),
            port=args.port,
            auto_port=args.port is None,
        )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
