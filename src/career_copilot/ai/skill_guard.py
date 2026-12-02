"""Candidate-owned technical skill allowlist checks for AI grounding."""

from __future__ import annotations

import re
from typing import Any

KNOWN_TECH_SKILLS: tuple[str, ...] = (
    "kubernetes",
    "terraform",
    "ansible",
    "docker",
    "python",
    "rust",
    "golang",
    "java",
    "c++",
    "c#",
    "php",
    "ruby",
    "swift",
    "kotlin",
    "typescript",
    "javascript",
    "react",
    "angular",
    "vuejs",
    "nextjs",
    "django",
    "flask",
    "fastapi",
    "spring",
    "kafka",
    "spark",
    "hadoop",
    "snowflake",
    "airflow",
    "dbt",
    "splunk",
    "qradar",
    "sentinel",
    "crowdstrike",
    "fortinet",
    "palo alto",
    "cisco",
    "sap",
    "salesforce",
    "power bi",
    "tableau",
    "graphql",
    "redis",
    "mongodb",
    "elasticsearch",
    "helm",
    "argocd",
    "jenkins",
    "gitlab ci",
    "postgresql",
    "sql",
    "linux",
    "wazuh",
    "prometheus",
    "grafana",
    "aws",
    "azure",
    "gcp",
)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").replace("’", "'")).strip().lower()


def _skill_in_blob(skill: str, norm_blob: str) -> bool:
    escaped = re.escape(skill)
    return re.search(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", norm_blob) is not None


def _chunks_from_cfg(cfg: Any) -> list[str]:
    if cfg is None:
        return []
    chunks = [str(s or "") for s in (getattr(cfg, "owned_skills", ()) or ())]
    chunks.extend(str(f or "") for f in (getattr(cfg, "facts", ()) or ()))
    for exp in getattr(cfg, "experiences", ()) or ():
        if isinstance(exp, dict):
            chunks.append(str(exp.get("role") or ""))
            chunks.extend(str(t or "") for t in (exp.get("tags") or ()))
            chunks.extend(str(b or "") for b in (exp.get("bullets") or ()))
    for proj in getattr(cfg, "projects", ()) or ():
        if isinstance(proj, dict):
            chunks.extend([str(proj.get("name") or ""), str(proj.get("summary") or "")])
            chunks.extend(str(t or "") for t in (proj.get("tags") or ()))
    preset = getattr(cfg, "preset", None)
    for track_spec in (getattr(preset, "cv_tracks", {}) or {}).values():
        chunks.extend(str(k or "") for k in (getattr(track_spec, "keywords", ()) or ()))
        chunks.append(str(getattr(track_spec, "profile", "") or ""))
        for cat in getattr(track_spec, "skills", ()) or ():
            if isinstance(cat, (tuple, list)) and len(cat) >= 2:
                chunks.extend(str(item or "") for item in cat[1])
    return chunks


def _chunks_from_payload(source_payload: dict[str, Any] | None) -> list[str]:
    if not isinstance(source_payload, dict):
        return []
    chunks = [str((source_payload.get("profile") or {}).get("summary") or "")]
    for row in source_payload.get("skills") or ():
        if isinstance(row, dict):
            chunks.extend(str(item or "") for item in (row.get("items") or ()))
    for exp in source_payload.get("experiences") or ():
        if isinstance(exp, dict):
            chunks.append(str(exp.get("role") or ""))
            chunks.extend(str(b or "") for b in (exp.get("bullets") or ()))
    for proj in source_payload.get("projects") or ():
        if isinstance(proj, dict):
            chunks.extend([str(proj.get("name") or ""), str(proj.get("stack") or "")])
            chunks.extend(str(b or "") for b in (proj.get("bullets") or ()))
    return chunks


def _candidate_allowed_blob(cfg: Any, source_payload: dict[str, Any] | None) -> str:
    return _norm(" ".join([*_chunks_from_cfg(cfg), *_chunks_from_payload(source_payload)]))


def find_unowned_skills(
    text: str,
    *,
    cfg: Any,
    source_payload: dict[str, Any] | None = None,
) -> tuple[str, ...]:
    """Detect known tech skills in ``text`` absent from the candidate's verified profile."""
    if cfg is None and not source_payload:
        return ()
    norm_text = _norm(text)
    if not norm_text:
        return ()
    allowed_blob = _candidate_allowed_blob(cfg, source_payload)
    missing: list[str] = []
    for skill in KNOWN_TECH_SKILLS:
        if _skill_in_blob(skill, norm_text) and not _skill_in_blob(skill, allowed_blob):
            missing.append(skill)
    return tuple(missing)


__all__ = ["KNOWN_TECH_SKILLS", "find_unowned_skills"]
