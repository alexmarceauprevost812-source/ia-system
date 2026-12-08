"""Frontière de sécurité entre les intentions de l'IA et le système."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Any

from .models import ActionRequest, ActionResult


class ActionBroker:
    """Valide et exécute un ensemble volontairement réduit d'actions."""

    ALLOWED_APPLICATIONS = {
        "firefox": "firefox",
        "code": "code",
        "gedit": "gedit",
        "kate": "kate",
    }
    MAX_FILES = 50

    def __init__(
        self,
        root: Path | str | None = None,
        execute: bool = False,
        provider: str = "ollama",
        model: str | None = "llama3.2:3b",
    ) -> None:
        self.root = Path(root or Path.cwd()).resolve()
        self.execute = execute
        self.provider = provider
        self.model = model

    def dispatch(
        self, request: ActionRequest, execute: bool | None = None
    ) -> ActionResult:
        handlers = {
            "respond": self._respond,
            "list_files": self._list_files,
            "show_settings": self._show_settings,
        }
        if request.name == "open_application":
            return self._open_application(request.arguments, execute=execute)
        handler = handlers.get(request.name)
        if handler is None:
            return ActionResult(
                False, f"Action refusée : {request.name!r} n'est pas autorisée."
            )
        return handler(request.arguments)

    @staticmethod
    def _respond(arguments: dict[str, Any]) -> ActionResult:
        message = arguments.get("message")
        if not isinstance(message, str) or not message.strip():
            return ActionResult(False, "La réponse de l'IA est vide ou invalide.")
        return ActionResult(True, message.strip())

    def _open_application(
        self, arguments: dict[str, Any], execute: bool | None = None
    ) -> ActionResult:
        name = arguments.get("name")
        if not isinstance(name, str):
            return ActionResult(False, "Le nom de l'application est invalide.")
        name = name.lower().strip()
        command = self.ALLOWED_APPLICATIONS.get(name)
        if command is None:
            allowed = ", ".join(sorted(self.ALLOWED_APPLICATIONS))
            return ActionResult(
                False,
                f"Application refusée : {name!r}. Applications autorisées : {allowed}.",
            )
        execution_allowed = self.execute if execute is None else execute
        if not execution_allowed:
            return ActionResult(
                True,
                f"Simulation : ouverture de {name}. Ajoute --execute pour l'autoriser.",
                {"application": name, "simulated": True},
            )
        executable = shutil.which(command)
        if executable is None:
            return ActionResult(
                False, f"L'application {name!r} n'est pas installée ou est introuvable."
            )
        try:
            process = subprocess.Popen(  # noqa: S603 - commande issue d'une liste fixe
                [executable],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            return ActionResult(False, f"Impossible d'ouvrir {name} : {exc}")
        return ActionResult(
            True,
            f"Ouverture de {name} autorisée.",
            {"application": name, "pid": process.pid, "simulated": False},
        )

    def _list_files(self, arguments: dict[str, Any]) -> ActionResult:
        raw_path = arguments.get("path", ".")
        if not isinstance(raw_path, str):
            return ActionResult(False, "Le chemin demandé est invalide.")
        candidate = (self.root / raw_path).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError:
            return ActionResult(False, "Accès refusé en dehors du dossier de travail.")
        if not candidate.is_dir():
            return ActionResult(False, f"Dossier introuvable : {raw_path}")
        try:
            entries = sorted(
                candidate.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())
            )
        except OSError as exc:
            return ActionResult(False, f"Lecture impossible : {exc}")
        names = [
            f"{entry.name}/" if entry.is_dir() else entry.name
            for entry in entries[: self.MAX_FILES]
        ]
        message = (
            f"{len(entries)} élément(s) dans {candidate} :\n" + "\n".join(names)
            if entries
            else f"Le dossier {candidate} est vide."
        )
        return ActionResult(
            True,
            message,
            {"path": str(candidate), "entries": names, "total": len(entries)},
        )

    def _show_settings(self, arguments: dict[str, Any]) -> ActionResult:
        if arguments:
            return ActionResult(False, "Cette action n'accepte aucun argument.")
        data = {
            "provider": self.provider,
            "model": self.model if self.provider != "regles" else None,
            "execute": self.execute,
            "root": str(self.root),
        }
        return ActionResult(
            True,
            (
                f"IA : {data['provider']}\nModèle : {data['model'] or 'aucun'}\n"
                f"Exécution réelle : {'oui' if self.execute else 'non'}\n"
                f"Dossier de travail : {data['root']}"
            ),
            data,
        )
