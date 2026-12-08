"""Frontière de sécurité entre les intentions de l'IA et le système."""

from __future__ import annotations

import platform
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .apparence import (
    BUILTIN_WALLPAPERS,
    THEMES,
    WALLPAPER_EXTENSIONS,
    AppearanceStore,
    MemoryAppearanceStore,
    apply_wallpaper,
    builtin_wallpaper,
    normalize_theme,
)
from .models import ActionRequest, ActionResult


class ActionBroker:
    """Valide et exécute un ensemble volontairement réduit d'actions."""

    ALLOWED_APPLICATIONS_BY_SYSTEM = {
        "linux": {
            "firefox": "firefox",
            "code": "code",
            "gedit": "gedit",
            "kate": "kate",
        },
        "windows": {
            "notepad": "notepad.exe",
            "explorer": "explorer.exe",
            "edge": "msedge.exe",
            "code": "code",
            "firefox": "firefox.exe",
        },
    }
    # Compatibilité avec les anciennes importations ; l'exécution utilise la
    # liste du système courant, jamais cette liste Linux directement.
    ALLOWED_APPLICATIONS = ALLOWED_APPLICATIONS_BY_SYSTEM["linux"]
    MAX_FILES = 50

    def __init__(
        self,
        root: Path | str | None = None,
        execute: bool = False,
        provider: str = "ollama",
        model: str | None = "llama3.2:3b",
        appearance: AppearanceStore | None = None,
        wallpaper_applier=None,
        system: str | None = None,
    ) -> None:
        self.root = Path(root or Path.cwd()).resolve()
        self.execute = execute
        self.provider = provider
        self.model = model
        self.system = (system or platform.system()).lower()
        self.allowed_applications = self.ALLOWED_APPLICATIONS_BY_SYSTEM.get(
            self.system, {}
        )
        self.appearance = appearance if appearance is not None else MemoryAppearanceStore()
        self.wallpaper_applier = wallpaper_applier or apply_wallpaper

    def dispatch(
        self, request: ActionRequest, execute: bool | None = None
    ) -> ActionResult:
        handlers = {
            "respond": self._respond,
            "list_files": self._list_files,
            "show_settings": self._show_settings,
            "set_theme": self._set_theme,
        }
        if request.name == "open_application":
            return self._open_application(request.arguments, execute=execute)
        if request.name == "set_wallpaper":
            return self._set_wallpaper(request.arguments, execute=execute)
        handler = handlers.get(request.name)
        if handler is None:
            return ActionResult.refusal(
                f"Action refusée : {request.name!r} n'est pas autorisée."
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
        if set(arguments) != {"name"}:
            return ActionResult.refusal(
                "Ouverture refusée : seul un nom d'application, sans argument, est accepté."
            )
        name = arguments.get("name")
        if not isinstance(name, str):
            return ActionResult(False, "Le nom de l'application est invalide.")
        name = name.lower().strip()
        if not name or any(separator in name for separator in ("/", "\\", ":")):
            return ActionResult.refusal(
                "Ouverture refusée : les chemins et commandes ne sont pas acceptés."
            )
        command = self.allowed_applications.get(name)
        if command is None:
            allowed = ", ".join(sorted(self.allowed_applications)) or "aucune"
            return ActionResult.refusal(
                f"Application refusée : {name!r}. Applications autorisées : {allowed}."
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
            return ActionResult.refusal("Accès refusé en dehors du dossier de travail.")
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

    def _set_theme(self, arguments: dict[str, Any]) -> ActionResult:
        raw = arguments.get("theme")
        if not isinstance(raw, str):
            return ActionResult(False, "Le nom du thème est invalide.")
        theme = normalize_theme(raw)
        if theme is None:
            choices = ", ".join(THEMES)
            return ActionResult.refusal(
                f"Thème inconnu : {raw[:40]!r}. Thèmes disponibles : {choices}."
            )
        try:
            self.appearance.set_theme(theme)
        except OSError as exc:
            return ActionResult(False, f"Impossible d'enregistrer le thème : {exc}")
        return ActionResult(True, f"Thème « {theme} » appliqué à ios-ia.", {"theme": theme})

    def _set_wallpaper(
        self, arguments: dict[str, Any], execute: bool | None = None
    ) -> ActionResult:
        raw_name = arguments.get("name")
        raw_path = arguments.get("path")
        if raw_name is not None:
            if not isinstance(raw_name, str):
                return ActionResult(False, "Le nom du fond d'écran est invalide.")
            candidate = builtin_wallpaper(raw_name)
            if candidate is None:
                return ActionResult.refusal(
                    f"Fond inconnu : {raw_name[:40]!r}. Fonds intégrés : "
                    + ", ".join(BUILTIN_WALLPAPERS)
                    + "."
                )
            raw_path = candidate.name
        else:
            if not isinstance(raw_path, str) or not raw_path.strip():
                return ActionResult(False, "Le chemin de l'image est invalide.")
            candidate = (self.root / raw_path).resolve()
            try:
                candidate.relative_to(self.root)
            except ValueError:
                return ActionResult.refusal("Accès refusé en dehors du dossier de travail.")
        if candidate.suffix.lower() not in WALLPAPER_EXTENSIONS:
            allowed = ", ".join(sorted(WALLPAPER_EXTENSIONS))
            return ActionResult.refusal(f"Format refusé. Formats acceptés : {allowed}.")
        if not candidate.is_file():
            return ActionResult(False, f"Image introuvable : {raw_path[:200]}")
        execution_allowed = self.execute if execute is None else execute
        if not execution_allowed:
            return ActionResult(
                True,
                f"Simulation : fond d'écran {candidate.name}. Ajoute --execute pour l'appliquer.",
                {"wallpaper": str(candidate), "simulated": True},
            )
        error = self.wallpaper_applier(candidate)
        if error:
            return ActionResult(False, error)
        try:
            self.appearance.set_wallpaper(candidate)
        except OSError:
            pass
        return ActionResult(
            True, f"Fond d'écran changé : {candidate.name}.", {"wallpaper": str(candidate)}
        )

    def _show_settings(self, arguments: dict[str, Any]) -> ActionResult:
        if arguments:
            return ActionResult(False, "Cette action n'accepte aucun argument.")
        data = {
            "provider": self.provider,
            "model": self.model if self.provider != "regles" else None,
            "execute": self.execute,
            "root": str(self.root),
            "theme": self.appearance.theme(),
        }
        return ActionResult(
            True,
            (
                f"IA : {data['provider']}\nModèle : {data['model'] or 'aucun'}\n"
                f"Exécution réelle : {'oui' if self.execute else 'non'}\n"
                f"Dossier de travail : {data['root']}\n"
                f"Thème : {data['theme']}"
            ),
            data,
        )
