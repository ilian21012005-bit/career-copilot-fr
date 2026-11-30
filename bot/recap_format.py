"""Formatage texte et HTML des récapitulatifs quotidiens de candidatures."""

from __future__ import annotations

import html
from urllib.parse import urlsplit

_CAMPAIGN_LABELS = {
    "stage": "Stages ciblés",
    "alternance": "Alternances ciblées",
    "job": "Jobs étudiants ciblés",
}


def safe_recap_url(raw: str | None) -> str:
    candidate = str(raw or "").strip()
    if not candidate or any(ord(ch) < 32 or ord(ch) == 127 or ch.isspace() for ch in candidate):
        return ""
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ""
    return candidate


def group_digest_items(digest: list[dict]) -> list[tuple[str, list[dict]]]:
    groups: list[tuple[str, list[dict]]] = []
    for campaign in ("stage", "alternance", "job"):
        items = [item for item in digest if item.get("campaign") == campaign]
        if items:
            items.sort(
                key=lambda x: (
                    str(x.get("zone") or ""),
                    float(x.get("distance_km") if x.get("distance_km") is not None else 999.0),
                    -int(x.get("score") or 0),
                    str(x.get("name") or ""),
                )
            )
            groups.append((campaign, items))
    others = [item for item in digest if item.get("campaign") not in _CAMPAIGN_LABELS]
    if others:
        groups.append(("autre", others))
    return groups


def format_digest_line(item: dict) -> str:
    title = str(item.get("title") or "").strip() or "Offre sans titre"
    company = str(item.get("name") or "").strip() or "Entreprise"
    city = str(item.get("city") or "").strip()
    zone = str(item.get("zone") or "").strip()
    dist = item.get("distance_km")
    source = str(item.get("source") or "").strip()
    link = item.get("url") or item.get("phone") or "sans lien"
    place_parts = [
        p for p in (city, zone if zone and zone.lower() not in city.lower() else "") if p
    ]
    if dist is not None:
        place_parts.append(f"{float(dist):.1f} km")
    if source:
        place_parts.append(source)
    place_str = f" ({' · '.join(place_parts)})" if place_parts else ""
    return f"- {title} — {company}{place_str} — {link}"


def format_summary_text(
    emailed: list[dict],
    digest: list[dict],
    relanced: list[str],
    replies: list[str],
    warnings: list[str],
) -> str:
    lines = ["Récap du matin", ""]
    if replies:
        lines.append("Réponses à traiter aujourd'hui :")
        lines.extend(f"- {item}" for item in replies)
        lines.append("")
    lines.append(f"Mails partis : {len(emailed)}")
    for item in emailed:
        title = str(item.get("title") or "").strip()
        title_suffix = f" ({title})" if title else ""
        lines.append(f"- {item['campaign']} — {item['name']}{title_suffix} — {item['email']}")
    if relanced:
        lines.append("")
        lines.append("Relances :")
        lines.extend(f"- {name}" for name in relanced)
    lines.append("")
    lines.append(f"Liens à ouvrir (pas d'email) : {len(digest)}")
    for campaign, items in group_digest_items(digest):
        label = _CAMPAIGN_LABELS.get(campaign, "Autres offres")
        lines.append(f"  [{label} : {len(items)}]")
        for item in items:
            lines.append("  " + format_digest_line(item))
    if warnings:
        lines.append("")
        lines.append("Notes :")
        lines.extend(f"- {item}" for item in warnings)
    return "\n".join(lines) + "\n"


def format_summary_html(
    emailed: list[dict],
    digest: list[dict],
    relanced: list[str],
    replies: list[str],
    warnings: list[str],
    *,
    pending_count: int = 0,
    new_rows: int = 0,
) -> str:
    sections: list[str] = []
    if replies:
        items_html = "".join(f"<li>{html.escape(str(r))}</li>" for r in replies)
        sections.append(f"<h2>Réponses à traiter</h2><ul>{items_html}</ul>")
    if emailed:
        sent_html = "".join(
            "<li>"
            f"<strong>{html.escape(str(item.get('campaign') or ''))}</strong> — "
            f"{html.escape(str(item.get('name') or ''))} "
            f"({html.escape(str(item.get('title') or 'Candidature'))}) · "
            f"<code>{html.escape(str(item.get('email') or ''))}</code></li>"
            for item in emailed
        )
        sections.append(f"<h2>Mails partis ({len(emailed)})</h2><ul>{sent_html}</ul>")
    if relanced:
        rel_html = "".join(f"<li>{html.escape(str(n))}</li>" for n in relanced)
        sections.append(f"<h2>Relances ({len(relanced)})</h2><ul>{rel_html}</ul>")

    for campaign, items in group_digest_items(digest):
        label = _CAMPAIGN_LABELS.get(campaign, "Autres offres")
        rows_html: list[str] = []
        for item in items:
            title = html.escape(str(item.get("title") or "Offre"))
            company = html.escape(str(item.get("name") or "Entreprise"))
            city = html.escape(str(item.get("city") or ""))
            zone = html.escape(str(item.get("zone") or ""))
            dist = item.get("distance_km")
            dist_txt = f" · {float(dist):.1f} km" if dist is not None else ""
            source = html.escape(str(item.get("source") or ""))
            meta = " · ".join(p for p in (city, zone, source) if p) + dist_txt
            safe_url = safe_recap_url(item.get("url"))
            link_html = (
                f'<a href="{html.escape(safe_url, quote=True)}">Ouvrir l\'annonce</a>'
                if safe_url
                else html.escape(str(item.get("phone") or "Contact direct"))
            )
            rows_html.append(
                "<li style='margin:0 0 10px;'>"
                f"<strong>{title}</strong> — {company}<br>"
                f"<span style='color:#475569;font-size:13px;'>{meta}</span> · {link_html}"
                "</li>"
            )
        sections.append(
            f"<h2>{html.escape(label)} ({len(items)})</h2>"
            f"<ul style='padding-left:18px;'>{''.join(rows_html)}</ul>"
        )

    if warnings:
        warn_html = "".join(f"<li>{html.escape(str(w))}</li>" for w in warnings)
        sections.append(f"<h2>Notes</h2><ul>{warn_html}</ul>")

    return (
        "<!doctype html><html lang='fr'><body style='font-family:system-ui,-apple-system,"
        "sans-serif;color:#0f172a;line-height:1.5;max-width:720px;margin:0 auto;padding:16px;'>"
        "<h1 style='font-size:20px;margin:0 0 8px;'>Récap candidatures</h1>"
        f"<p style='color:#475569;font-size:13px;margin:0 0 16px;'>"
        f"Mails partis : {len(emailed)} · Liens à ouvrir : {len(digest)} · "
        f"File en attente : {pending_count} · Nouvelles lignes Excel : {new_rows}</p>"
        + "".join(sections)
        + "</body></html>"
    )
