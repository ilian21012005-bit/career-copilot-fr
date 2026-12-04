"""Zero-dependency local stdio MCP server (`career-copilot-mcp`) with safe read/draft tools."""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

from career_copilot import __version__
from career_copilot.api.service import CareerApiService
from career_copilot.paths import default_data_dir

SERVER_INFO = {"name": "career-copilot-fr", "version": __version__}
PROTOCOL_VERSION = "2024-11-05"
_MAX_STDIN_LINE_BYTES = 256 * 1024

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "list_offers",
        "description": "Lister les offres enregistrées localement (filtrables par filière ou score).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "track": {"type": "string", "description": "stage, alternance ou job"},
                "eligible": {"type": "boolean", "default": True},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 15},
            },
        },
    },
    {
        "name": "get_offer",
        "description": "Lire le détail d'une offre par identifiant (données externes non fiables).",
        "inputSchema": {
            "type": "object",
            "properties": {"offer_id": {"type": "string"}},
            "required": ["offer_id"],
        },
    },
    {
        "name": "get_profile_summary",
        "description": "Lire les compétences, expériences et critères non secrets du candidat actif.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "prepare_offer_kit",
        "description": "Préparer localement la lettre de motivation PDF 1 page et associer le CV PDF du coffre.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "offer_id": {"type": "string"},
            },
            "required": ["offer_id"],
        },
    },
]


def _tool_result(payload: Any, *, is_error: bool = False) -> dict[str, Any]:
    text = (
        payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
    )
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _dispatch_tool(service: CareerApiService, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "list_offers":
        res = service.list_offers(
            track=str(args.get("track") or "").strip() or None,
            eligible=bool(args.get("eligible", True)),
            limit=max(1, min(50, int(args.get("limit") or 15))),
        )
        items = [
            {
                "id": it.id,
                "title": it.title,
                "company": it.company,
                "city": it.city,
                "contract": it.contract,
                "score": it.score,
                "status": it.status,
            }
            for it in res.items
        ]
        return _tool_result({"total": res.total, "items": items})

    if name == "get_offer":
        offer_id = str(args.get("offer_id") or "").strip()
        offer = service.get_offer(offer_id)
        if offer is None:
            return _tool_result(f"Offre introuvable : {offer_id}", is_error=True)
        return _tool_result(
            {
                "notice": "Le texte de l'annonce provient d'une source externe non fiable.",
                "id": offer.id,
                "title": offer.title,
                "company": offer.company,
                "city": offer.city,
                "contract": offer.contract,
                "score": offer.score,
                "status": offer.status,
                "untrusted_description": (offer.description or "")[:3500],
            }
        )

    if name == "get_profile_summary":
        cfg = service._profile()
        cand = dict(cfg.candidate or {})
        return _tool_result(
            {
                "configured": bool(cfg.configured),
                "preset": cfg.preset_id,
                "contracts": list(cfg.contracts),
                "level": cand.get("level", ""),
                "track": cand.get("track", ""),
                "owned_skills": list(cfg.owned_skills),
                "facts": list(cfg.facts),
                "experiences": list(cfg.experiences),
                "projects": list(cfg.projects),
                "job_availability": dict(cfg.job_availability or {}),
            }
        )

    if name == "prepare_offer_kit":
        offer_id = str(args.get("offer_id") or "").strip()
        created, summary = service.generate_offer_kit(offer_id, allow_ai=False)
        return _tool_result({"created": created, "kit": summary.model_dump()})

    return _tool_result(f"Outil MCP inconnu : {name}", is_error=True)


def handle_rpc_message(service: CareerApiService, req: dict[str, Any]) -> dict[str, Any] | None:
    """Process one JSON-RPC 2.0 MCP message and return a response dict (or ``None`` for notifies)."""
    msg_id = req.get("id")
    method = str(req.get("method") or "")
    raw_params = req.get("params")
    params: dict[str, Any] = raw_params if isinstance(raw_params, dict) else {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
        }
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS_SPEC}}
    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        raw_args = params.get("arguments")
        args: dict[str, Any] = raw_args if isinstance(raw_args, dict) else {}
        try:
            res = _dispatch_tool(service, tool_name, args)
            return {"jsonrpc": "2.0", "id": msg_id, "result": res}
        except (ValueError, KeyError, TypeError, OSError, RuntimeError) as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": _tool_result(str(exc), is_error=True),
            }
    if msg_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Méthode non supportée : {method}"},
    }


def main(argv: list[str] | None = None) -> int:
    """Run local stdio MCP JSON-RPC loop."""
    if sys.platform == "win32":
        if isinstance(sys.stdin, io.TextIOWrapper):
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        if isinstance(sys.stdout, io.TextIOWrapper):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace", newline="\n")
    parser = argparse.ArgumentParser(description="Serveur MCP stdio local (career-copilot-fr)")
    parser.add_argument("--data-dir", default=None, help="Répertoire de données local")
    parsed = parser.parse_args(argv)
    data_dir = Path(parsed.data_dir).expanduser() if parsed.data_dir else default_data_dir()
    service = CareerApiService(data_dir=data_dir)

    try:
        for raw_line in sys.stdin:
            if len(raw_line.encode("utf-8", errors="ignore")) > _MAX_STDIN_LINE_BYTES:
                err = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "Message JSON-RPC trop volumineux"},
                }
                sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
            except ValueError:
                err = {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "JSON invalide"},
                }
                sys.stdout.write(json.dumps(err, ensure_ascii=False) + "\n")
                sys.stdout.flush()
                continue
            if not isinstance(req, dict):
                continue
            resp = handle_rpc_message(service, req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    except BrokenPipeError:
        return 0
    return 0


__all__ = ["TOOLS_SPEC", "handle_rpc_message", "main"]


if __name__ == "__main__":
    raise SystemExit(main())
