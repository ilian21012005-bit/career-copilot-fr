"""Validate and package Chromium & Firefox MV3 browser extension bundles."""

from __future__ import annotations

import argparse
import json
import re
import tomllib
import zipfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
EXT_DIR = REPO_ROOT / "extension"
PYPROJECT_PATH = REPO_ROOT / "pyproject.toml"

BUNDLE_FILES: tuple[str, ...] = (
    "background.js",
    "content.js",
    "popup.html",
    "popup.css",
    "popup.js",
    "icon-16.png",
    "icon-48.png",
    "icon-128.png",
    "icon.svg",
)
_FORBIDDEN_JS_RE = re.compile(r"innerHTML|outerHTML|eval\s*\(|new\s+Function|\.submit\(\)")
_FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def _project_version() -> str:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _load_manifest(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Manifest introuvable : {path}")
    parsed = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"Manifest JSON invalide : {path}")
    return parsed


def validate_extension(*, ext_dir: Path = EXT_DIR) -> tuple[str, dict[str, Any], dict[str, Any]]:
    """Validate Chrome and Firefox MV3 manifests, version parity, assets, and HITL safety."""
    expected_version = _project_version()
    chrome_manifest = _load_manifest(ext_dir / "manifest.json")
    firefox_manifest = _load_manifest(ext_dir / "manifest.firefox.json")

    for label, manifest in (("chrome", chrome_manifest), ("firefox", firefox_manifest)):
        if manifest.get("manifest_version") != 3:
            raise ValueError(f"[{label}] manifest_version=3 requis")
        if manifest.get("version") != expected_version:
            raise ValueError(
                f"[{label}] version={manifest.get('version')!r} != pyproject.toml {expected_version!r}"
            )
        if manifest.get("host_permissions") != ["http://127.0.0.1/*", "http://localhost/*"]:
            raise ValueError(f"[{label}] host_permissions doit rester strictement loopback")

    chrome_bg = chrome_manifest.get("background") or {}
    if chrome_bg.get("service_worker") != "background.js" or "scripts" in chrome_bg:
        raise ValueError("[chrome] background doit utiliser uniquement service_worker")
    if "browser_specific_settings" in chrome_manifest:
        raise ValueError("[chrome] browser_specific_settings doit être absent du manifest Chrome")

    ff_bg = firefox_manifest.get("background") or {}
    if ff_bg.get("scripts") != ["background.js"] or "service_worker" in ff_bg:
        raise ValueError("[firefox] background doit utiliser uniquement scripts")
    gecko_id = str(
        ((firefox_manifest.get("browser_specific_settings") or {}).get("gecko") or {}).get("id")
        or ""
    )
    if not gecko_id or gecko_id.endswith(".invalid"):
        raise ValueError(f"[firefox] browser_specific_settings.gecko.id invalide : {gecko_id!r}")

    for rel in BUNDLE_FILES:
        asset = ext_dir / rel
        if not asset.is_file():
            raise FileNotFoundError(f"Ressource extension manquante : {asset}")
        if rel.endswith(".js"):
            code = asset.read_text(encoding="utf-8")
            if _FORBIDDEN_JS_RE.search(code):
                raise ValueError(f"Motif interdit détecté dans extension/{rel}")

    return expected_version, chrome_manifest, firefox_manifest


def _write_deterministic_zip(
    dest_zip: Path,
    *,
    ext_dir: Path,
    manifest_bytes: bytes,
) -> Path:
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        info = zipfile.ZipInfo("manifest.json", date_time=_FIXED_ZIP_TIME)
        info.external_attr = 0o644 << 16
        zf.writestr(info, manifest_bytes)
        for rel in sorted(BUNDLE_FILES):
            src = ext_dir / rel
            item_info = zipfile.ZipInfo(rel, date_time=_FIXED_ZIP_TIME)
            item_info.external_attr = 0o644 << 16
            zf.writestr(item_info, src.read_bytes())
    return dest_zip


def build_extension_zips(
    out_dir: Path,
    *,
    ext_dir: Path = EXT_DIR,
) -> tuple[Path, Path]:
    """Build deterministic Chrome and Firefox MV3 ZIP packages into ``out_dir``."""
    version, _, _ = validate_extension(ext_dir=ext_dir)
    chrome_zip = _write_deterministic_zip(
        out_dir / f"career-copilot-fr-extension-chrome-{version}.zip",
        ext_dir=ext_dir,
        manifest_bytes=(ext_dir / "manifest.json").read_bytes(),
    )
    firefox_zip = _write_deterministic_zip(
        out_dir / f"career-copilot-fr-extension-firefox-{version}.zip",
        ext_dir=ext_dir,
        manifest_bytes=(ext_dir / "manifest.firefox.json").read_bytes(),
    )
    return chrome_zip, firefox_zip


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Valider et packager l'extension Career Copilot FR (Chrome & Firefox MV3)."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Valider les manifests et ressources sans écrire d'archives ZIP.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=REPO_ROOT / "dist",
        help="Dossier cible des archives ZIP (défaut : dist/).",
    )
    args = parser.parse_args(argv)
    version, _, _ = validate_extension()
    if args.check:
        print(f"[package_extension] OK — manifests Chrome & Firefox v{version} valides.")
        return 0
    chrome_zip, firefox_zip = build_extension_zips(args.out_dir)
    print(f"[package_extension] OK — {chrome_zip.name}, {firefox_zip.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
