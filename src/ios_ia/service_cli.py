"""Processus JSONL du service système, sans IA ni interface utilisateur."""

from __future__ import annotations

import argparse
import json
import sys

from .actions import ActionBroker
from .journal import journal_from_path
from .models import ActionRequest, ActionResult
from .service import SystemService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ios-ia-service",
        description="Service système ios-ia autonome utilisant JSON Lines sur stdio.",
    )
    parser.add_argument("--root", default=".", help="dossier de travail autorisé")
    parser.add_argument("--execute", action="store_true", help="autoriser le mode réel")
    parser.add_argument("--journal", default=None, help="fichier JSONL ou :memory:")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    broker = ActionBroker(
        root=args.root,
        execute=args.execute,
        provider="service",
        model=None,
    )
    service = SystemService(broker=broker, journal=journal_from_path(args.journal))
    for line in sys.stdin:
        try:
            payload = json.loads(line)
            if not isinstance(payload, dict):
                raise ValueError("La requête doit être un objet JSON.")
            action = payload.get("action")
            arguments = payload.get("arguments", {})
            if not isinstance(action, str) or not isinstance(arguments, dict):
                raise ValueError("Action ou arguments invalides.")
            result = service.dispatch(ActionRequest(action, arguments), brain="service")
        except (ValueError, json.JSONDecodeError) as exc:
            result = ActionResult(False, f"Requête invalide : {exc}")
        print(json.dumps(result.__dict__, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
