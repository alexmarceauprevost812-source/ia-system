"""Processus JSONL du service système, sans IA ni interface utilisateur."""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
from typing import Any

from .actions import ActionBroker
from .apparence import AppearanceStore
from .journal import journal_from_path
from .models import ActionRequest, ActionResult
from .permissions import PermissionPolicy
from .service import SystemService


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ios-ia-service",
        description="Service système ios-ia autonome utilisant JSON Lines sur stdio.",
    )
    parser.add_argument("--root", default=".", help="dossier de travail autorisé")
    parser.add_argument("--execute", action="store_true", help="autoriser le mode réel")
    parser.add_argument("--journal", default=None, help="fichier JSONL ou :memory:")
    parser.add_argument(
        "--permissions",
        default=os.getenv("IOS_IA_PERMISSIONS"),
        help="fichier JSON des permissions (créé avec les défauts si absent)",
    )
    parser.add_argument("--provider", default="service", help=argparse.SUPPRESS)
    parser.add_argument("--model", default=None, help=argparse.SUPPRESS)
    return parser


class JsonlServiceSession:
    """Une session bidirectionnelle, y compris pour la confirmation humaine."""

    def __init__(self, service: SystemService) -> None:
        self.service = service

    @staticmethod
    def _write(payload: dict[str, Any]) -> None:
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), flush=True)

    def _write_result(self, request_id, result: ActionResult) -> None:
        if request_id is None:
            # Compatibilité avec le protocole initial à une ligne.
            self._write(result.__dict__)
        else:
            self._write({"id": request_id, "type": "result", "result": result.__dict__})

    def _confirm(self, request_id, request: ActionRequest) -> bool:
        self._write(
            {
                "id": request_id,
                "type": "confirmation_required",
                "action": request.name,
                "arguments": request.arguments,
            }
        )
        line = sys.stdin.readline()
        if not line:
            return False
        try:
            answer = json.loads(line)
        except json.JSONDecodeError:
            return False
        return bool(
            isinstance(answer, dict)
            and answer.get("id") == request_id
            and answer.get("type") == "confirmation"
            and answer.get("confirmed") is True
        )

    def _handle(self, payload: dict[str, Any], request_id) -> ActionResult:
        operation = payload.get("operation", "dispatch")
        if operation == "state":
            return ActionResult(True, "État du service.", self.service.state())
        if operation == "recent_actions":
            limit = payload.get("limit", 10)
            if not isinstance(limit, int) or isinstance(limit, bool):
                raise ValueError("La limite du journal doit être un entier.")
            return ActionResult(
                True, "Journal du service.", {"events": self.service.recent_actions(limit)}
            )
        if operation == "permissions":
            return ActionResult(
                True, "Permissions du service.", {"permissions": self.service.permissions()}
            )
        if operation == "verify_journal":
            verification = self.service.verify_journal()
            data = {"available": verification is not None}
            if verification is not None:
                data.update({"intact": verification[0], "explanation": verification[1]})
            return ActionResult(True, "Vérification du journal.", data)
        if operation != "dispatch":
            raise ValueError(f"Opération inconnue : {operation!r}.")

        action = payload.get("action")
        arguments = payload.get("arguments", {})
        if not isinstance(action, str) or not isinstance(arguments, dict):
            raise ValueError("Action ou arguments invalides.")
        brain = payload.get("brain", "service")
        if not isinstance(brain, str):
            brain = "service"
        can_confirm = request_id is not None and payload.get("can_confirm") is True
        confirm = (
            (lambda request: self._confirm(request_id, request)) if can_confirm else None
        )
        # Aucun drapeau « confirmed » entrant n'est accepté : seule la réponse à
        # la demande de confirmation émise par ce service peut autoriser l'action.
        return self.service.dispatch(
            ActionRequest(action, arguments), confirm=confirm, brain=brain,
            untrusted=payload.get("untrusted") is True,
        )

    def run(self) -> int:
        while True:
            line = sys.stdin.readline()
            if not line:
                return 0
            request_id = None
            try:
                payload = json.loads(line)
                if not isinstance(payload, dict):
                    raise ValueError("La requête doit être un objet JSON.")
                request_id = payload.get("id")
                result = self._handle(payload, request_id)
            except (ValueError, json.JSONDecodeError) as exc:
                result = ActionResult(False, f"Requête invalide : {exc}")
            self._write_result(request_id, result)


EMBEDDED_SERVICE_FLAG = "--ios-ia-service"


def _utf8_stdio() -> None:
    """Le protocole JSONL est toujours en UTF-8, même sous Windows (cp1252 par défaut).

    Dans un .exe sans console (interface graphique), Python peut démarrer sans
    sys.stdin/sys.stdout : on les rouvre alors sur les tubes hérités.
    """

    if sys.stdin is None:
        sys.stdin = io.TextIOWrapper(io.FileIO(0, "r"), encoding="utf-8")
    elif hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = io.TextIOWrapper(io.FileIO(1, "w"), encoding="utf-8", line_buffering=True)
    elif hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")


def run_embedded_service_if_requested() -> None:
    """Dans un .exe, le service est lancé en relançant le même .exe avec ce drapeau."""

    if len(sys.argv) > 1 and sys.argv[1] == EMBEDDED_SERVICE_FLAG:
        raise SystemExit(main(sys.argv[2:]))


def main(argv: list[str] | None = None) -> int:
    try:
        _utf8_stdio()
    except (OSError, ValueError) as exc:
        print(f"ios-ia-service : entrées/sorties indisponibles ({exc})", file=sys.stderr)
        return 2
    args = build_parser().parse_args(argv)
    try:
        policy = PermissionPolicy.from_file(args.permissions)
        broker = ActionBroker(
            root=args.root,
            execute=args.execute,
            provider=args.provider,
            model=args.model,
            appearance=AppearanceStore(),
        )
        service = SystemService(
            broker=broker,
            policy=policy,
            journal=journal_from_path(args.journal),
        )
    except (OSError, ValueError) as exc:
        print(f"ios-ia-service : {exc}", file=sys.stderr)
        return 2
    return JsonlServiceSession(service).run()


if __name__ == "__main__":
    raise SystemExit(main())
