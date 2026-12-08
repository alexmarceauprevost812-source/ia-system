"""Frontière de sécurité entre les intentions de l'IA et le système."""

from __future__ import annotations

import os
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
    personal_wallpaper,
    normalize_theme,
)
from .models import ActionRequest, ActionResult
from . import agenda, espace, pouvoirs


def json_load_list(path: Path) -> list:
    import json

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Reçu de rangement illisible : {exc}") from exc
    if not isinstance(data, list):
        raise ValueError("Reçu de rangement invalide.")
    return data


class ActionBroker:
    """Valide et exécute un ensemble volontairement réduit d'actions."""

    ALLOWED_APPLICATIONS_BY_SYSTEM = {
        "linux": {
            "firefox": "firefox",
            "code": "code",
            "gedit": "gedit",
            "kate": "kate",
            # Applications de LexOS Pro (présentes seulement dans LexOS).
            "parametres": "lexos-settings",
            "moniteur": "lexos-diagnostic",
            "musique": "lexos-musique",
            "boutique": "lexos-logitheque",
            "terminal": "lexos-pro-terminal",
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
        status_collector=None,
        downloads_dir: Path | str | None = None,
        receipts_dir: Path | str | None = None,
        home: Path | str | None = None,
        folder_opener=None,
        lexos_runner=None,
        brightness_checker=None,
        in_wsl=None,
        espace_folder: Path | str | None = None,
        connexions_folder: Path | str | None = None,
        file_opener=None,
        connexion_launcher=None,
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
        self.status_collector = status_collector or pouvoirs.collect_status
        self.downloads_dir = Path(downloads_dir) if downloads_dir else pouvoirs.default_downloads_dir()
        self.receipts_dir = Path(receipts_dir) if receipts_dir else None
        self.home = Path(home) if home else None
        self.folder_opener = folder_opener or pouvoirs.open_folder
        self.lexos_runner = lexos_runner or pouvoirs.run_lexos_command
        self.brightness_checker = brightness_checker or pouvoirs.verify_brightness
        self.in_wsl = pouvoirs.running_in_wsl() if in_wsl is None else in_wsl
        self.espace_folder = Path(espace_folder) if espace_folder else None
        self.connexions_folder = Path(connexions_folder) if connexions_folder else None
        self.file_opener = file_opener or espace.open_path
        self.connexion_launcher = connexion_launcher or espace.launch_connexion

    def dispatch(
        self, request: ActionRequest, execute: bool | None = None
    ) -> ActionResult:
        handlers = {
            "respond": self._respond,
            "list_files": self._list_files,
            "show_settings": self._show_settings,
            "set_theme": self._set_theme,
            "system_status": self._system_status,
            "find_files": self._find_files,
            "biggest_files": self._biggest_files,
        }
        if request.name == "lexos_luminosite":
            return self._lexos_luminosite(request.arguments, execute=execute)
        if request.name == "lexos_capture":
            return self._lexos_capture(request.arguments, execute=execute)
        if request.name == "open_folder":
            return self._open_folder(request.arguments, execute=execute)
        if request.name == "agenda_list":
            return self._agenda_list(request.arguments)
        if request.name == "agenda_add":
            return self._agenda_add(request.arguments, execute=execute)
        if request.name == "open_espace":
            return self._open_espace(request.arguments, execute=execute)
        if request.name == "use_connexion":
            return self._use_connexion(request.arguments, execute=execute)
        if request.name == "organize_downloads":
            return self._organize_downloads(request.arguments, execute=execute)
        if request.name == "undo_organize":
            return self._undo_organize(request.arguments, execute=execute)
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
    def _agenda_day(text) -> "agenda.date":
        today = agenda.date.today()
        cleaned = (text or "").strip().lower() if isinstance(text, str) else ""
        if cleaned in {"", "aujourd'hui", "aujourd’hui", "aujourdhui", "today"}:
            return today
        if cleaned == "demain":
            return today + agenda.timedelta(days=1)
        if cleaned in {"apres-demain", "après-demain"}:
            return today + agenda.timedelta(days=2)
        return agenda.parse_day(cleaned, today)

    def _agenda_list(self, arguments: dict[str, Any]) -> ActionResult:
        try:
            day = self._agenda_day(arguments.get("jour"))
        except (ValueError, TypeError):
            return ActionResult(False, "Je n'ai pas compris le jour (ex. : demain, 20/12).")
        return ActionResult(True, agenda.format_day(day))

    def _agenda_add(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        title = arguments.get("titre")
        if not isinstance(title, str) or not title.strip():
            return ActionResult(False, "Il manque le nom de l'événement.")
        heure = arguments.get("heure") or ""
        rappel = arguments.get("rappel", 15)
        try:
            day = self._agenda_day(arguments.get("jour"))
            heure_ok = agenda.parse_time(heure) if isinstance(heure, str) and heure.strip() else ""
            reminders = [int(rappel)] if heure_ok and rappel in {15, 30, 60, 120} else []
        except (ValueError, TypeError):
            return ActionResult(False, "Je n'ai pas compris le jour ou l'heure (ex. : 20/12 à 14 h).")
        quand = f"{agenda.date_longue(day)}" + (f" à {heure_ok}" if heure_ok else "")
        if not (self.execute if execute is None else execute):
            return ActionResult(True, f"Simulation : « {title.strip()} » le {quand}. Ajoute --execute pour l'écrire.",
                                {"simulated": True})
        agenda.add(day, heure_ok, title.strip()[:120], reminders)
        rappel_txt = f" Rappel {agenda.label(reminders[0])} avant." if reminders else ""
        return ActionResult(True, f"Ajouté à l'agenda : « {title.strip()} », {quand}.{rappel_txt}",
                            {"simulated": False})

    def _open_espace(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        name = arguments.get("name")
        item = espace.espace_item(name, self.espace_folder) if isinstance(name, str) else None
        if item is None:
            names = ", ".join(i["name"] for i in espace.list_espace(self.espace_folder)[:10]) or "vide"
            return ActionResult(False, f"Ce fichier n'est pas dans Mon espace. Mon espace : {names}.")
        if item.suffix.lower() in espace.EXECUTABLE_SUFFIXES:
            return ActionResult.refusal(
                f"Ouverture refusée : {item.name} est un programme ou un script. Ouvre-le toi-même si tu lui fais confiance."
            )
        if not (self.execute if execute is None else execute):
            return ActionResult(True, f"Simulation : ouverture de {item.name}. Ajoute --execute pour l'autoriser.",
                                {"simulated": True})
        error = self.file_opener(item)
        if error:
            return ActionResult(False, error)
        return ActionResult(True, f"J'ouvre {item.name} ({espace.kind_of(item)}).", {"simulated": False})

    def _use_connexion(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        if set(arguments) - {"name", "_apercu"}:
            return ActionResult.refusal("Connexion refusée : seul le nom de la connexion est accepté.")
        connexion = espace.find_connexion(arguments.get("name"), self.connexions_folder)
        if connexion is None:
            names = ", ".join(c["nom"] for c in espace.list_connexions(self.connexions_folder)) or "aucune"
            return ActionResult(False, f"Connexion inconnue. Tes connexions : {names}.")
        if not (self.execute if execute is None else execute):
            return ActionResult(True, f"Simulation : lancement de « {connexion['nom']} ». Ajoute --execute pour l'autoriser.",
                                {"simulated": True})
        error = self.connexion_launcher(connexion)
        if error:
            return ActionResult(False, error)
        return ActionResult(True, f"« {connexion['nom']} » est lancé.", {"simulated": False})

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
        if name in {"claude", "claude-code", "claudecode"}:
            return self._open_claude(name, execute=execute)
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

    def _open_claude(self, name: str, execute: bool | None = None) -> ActionResult:
        """« ouvre Claude » : l'application Claude de bureau si elle est installée,
        sinon claude.ai dans le navigateur. « ouvre Claude Code » : le terminal avec
        Claude Code. Des chemins et une adresse FIXES — rien ne vient de l'IA."""
        from . import lanceur

        code = name != "claude"
        if not (self.execute if execute is None else execute):
            label = "Claude Code dans le terminal" if code else "Claude"
            return ActionResult(True, f"Simulation : ouverture de {label}. Ajoute --execute pour l'autoriser.",
                                {"application": name, "simulated": True})
        if code:
            error = lanceur.open_terminal_with(["claude"])
            return ActionResult(error is None, error or "J'ouvre Claude Code dans le terminal.",
                                {"application": "claude-code", "simulated": False})
        app = lanceur.claude_desktop()
        if app is not None:
            try:
                if os.name == "nt":
                    os.startfile(str(app))  # type: ignore[attr-defined]  # noqa: S606
                else:
                    subprocess.Popen([str(app)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603
                                     stderr=subprocess.DEVNULL, start_new_session=True)
                return ActionResult(True, "J'ouvre l'application Claude.", {"application": "claude", "simulated": False})
            except OSError:
                pass
        import webbrowser

        webbrowser.open("https://claude.ai/new")
        return ActionResult(True, "J'ouvre Claude dans ton navigateur (claude.ai).",
                            {"application": "claude", "simulated": False})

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

    # --- Pouvoirs système -------------------------------------------------

    def _system_status(self, arguments: dict[str, Any]) -> ActionResult:
        try:
            status = self.status_collector()
        except Exception as exc:  # psutil absent ou mesure impossible
            return ActionResult(False, f"Impossible de mesurer l'état de l'ordi : {exc}")
        return ActionResult(True, pouvoirs.format_status(status), {"status_checked": True})

    def _find_files(self, arguments: dict[str, Any]) -> ActionResult:
        """Chercher par le sens : genre, période, mots proches, contenu des documents."""
        from . import recherche

        query = arguments.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > 200:
            return ActionResult(False, "Dis-moi quoi chercher, par exemple : « la photo du camion de l'hiver passé ».")
        message, count = recherche.answer(query, pouvoirs.search_roots(self.home))
        return ActionResult(True, message, {"found": count})

    def _biggest_files(self, arguments: dict[str, Any]) -> ActionResult:
        found = pouvoirs.biggest_files(pouvoirs.search_roots(self.home))
        if not found:
            return ActionResult(True, "Aucun fichier de plus de 50 Mo dans tes dossiers personnels.", {"found": 0})
        lines = ["Les plus gros fichiers dans tes dossiers personnels :"]
        lines += [f"   {pouvoirs._size(size)}  {path.name}  —  {path.parent}" for path, size in found]
        lines.append("ios-ia n'efface rien : à toi de décider quoi supprimer ou déplacer sur ta clé.")
        return ActionResult(True, "\n".join(lines), {"found": len(found)})

    def _open_folder(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        name = arguments.get("name")
        if not isinstance(name, str):
            return ActionResult(False, "Le nom du dossier est invalide.")
        folder = pouvoirs.personal_folder(name, self.home)
        if folder is None:
            choices = ", ".join(pouvoirs.PERSONAL_FOLDERS)
            return ActionResult.refusal(f"Dossier refusé : {name[:40]!r}. Dossiers permis : {choices}.")
        if not self._execution_allowed(execute):
            return ActionResult(True, f"Simulation : ouverture de {folder}. Ajoute --execute pour l'ouvrir.", {"simulated": True})
        error = self.folder_opener(folder)
        if error:
            return ActionResult(False, error)
        return ActionResult(True, f"Dossier ouvert : {folder}.", {"opened": folder.name})

    def _lexos_luminosite(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        niveau = arguments.get("niveau")
        if isinstance(niveau, bool) or not isinstance(niveau, int):
            return ActionResult(False, "Donne un niveau de luminosité en pourcentage, par exemple 60.")
        if not 10 <= niveau <= 100:
            return ActionResult.refusal(
                "Luminosité refusée : entre 10 et 100 % seulement (en dessous, l'écran devient noir)."
            )
        if self.in_wsl:
            return ActionResult(
                False,
                "Ici, je roule dans le Portail (WSL) : c'est Windows qui affiche l'image, alors "
                "Linux ne peut pas changer la luminosité de ton écran. Utilise la télécommande "
                "de ta TV ou les réglages d'affichage de Windows.",
                {"wsl": True},
            )
        if not self._execution_allowed(execute):
            return ActionResult(True, f"Simulation : luminosité à {niveau} %. Ajoute --execute pour l'appliquer.", {"simulated": True})
        error = self.lexos_runner(["lexos-brightness", str(niveau)])
        if error:
            return ActionResult(False, error)
        applied = self.brightness_checker(niveau)
        if applied is False:
            return ActionResult(
                False,
                "Ton écran n'a pas changé : dans le Portail (machine virtuelle) ou sur une TV en "
                "HDMI, Linux ne peut pas régler la luminosité. Utilise la télécommande de ta TV "
                "ou les réglages d'affichage de Windows.",
            )
        if applied is None:
            return ActionResult(
                True,
                f"Commande envoyée (luminosité {niveau} %), mais je ne peux pas vérifier si ton "
                "écran l'a appliquée : un écran virtuel (Portail) ou une TV en HDMI l'ignore "
                "souvent. Si rien n'a changé, utilise la télécommande de ta TV.",
                {"niveau": niveau, "verified": False},
            )
        return ActionResult(True, f"Luminosité réglée à {niveau} %.", {"niveau": niveau, "verified": True})

    def _lexos_capture(self, arguments: dict[str, Any], execute: bool | None = None) -> ActionResult:
        if not self._execution_allowed(execute):
            return ActionResult(True, "Simulation : capture de tout l'écran. Ajoute --execute pour la prendre.", {"simulated": True})
        error = self.lexos_runner(["lexos-capture"])
        if error:
            return ActionResult(False, error)
        return ActionResult(True, "Capture d'écran prise : elle est dans ton dossier Images.", {"captured": True})

    def _execution_allowed(self, execute: bool | None) -> bool:
        return self.execute if execute is None else execute

    def _organize_downloads(
        self, arguments: dict[str, Any], execute: bool | None = None
    ) -> ActionResult:
        folder = self.downloads_dir
        if not folder.is_dir():
            return ActionResult(False, f"Dossier Téléchargements introuvable : {folder}")
        plan = pouvoirs.plan_downloads(folder)
        if not plan:
            return ActionResult(
                True, "Rien à ranger : ton dossier Téléchargements est déjà en ordre.",
                {"nothing_to_do": True},
            )
        summary = pouvoirs.summarize_plan(plan)
        if not self._execution_allowed(execute):
            return ActionResult(
                True, f"Simulation : {summary} Ajoute --execute pour ranger.",
                {"simulated": True, "preview": summary},
            )
        try:
            moved, _receipt = pouvoirs.apply_plan(plan, self.receipts_dir)
        except OSError as exc:
            return ActionResult(False, f"Rangement interrompu : {exc}")
        return ActionResult(
            True,
            f"{moved} fichier(s) rangé(s) dans {folder}. Dis « annule le rangement » "
            "pour tout remettre comme avant.",
            {"moved": moved},
        )

    def _undo_organize(
        self, arguments: dict[str, Any], execute: bool | None = None
    ) -> ActionResult:
        receipt = pouvoirs.latest_receipt(self.receipts_dir)
        if receipt is None:
            return ActionResult(
                True, "Aucun rangement à annuler.", {"nothing_to_do": True}
            )
        try:
            moves = json_load_list(receipt)
        except ValueError as exc:
            return ActionResult(False, str(exc))
        folder = self.downloads_dir.resolve()
        for move in moves:
            for key in ("de", "vers"):
                try:
                    Path(move[key]).resolve().relative_to(folder)
                except (KeyError, TypeError, ValueError):
                    return ActionResult.refusal(
                        "Reçu de rangement refusé : il pointe hors du dossier Téléchargements."
                    )
        summary = f"remettre {len(moves)} fichier(s) à leur place d'origine"
        if not self._execution_allowed(execute):
            return ActionResult(
                True, f"Simulation : {summary}. Ajoute --execute pour annuler.",
                {"simulated": True, "preview": summary.capitalize() + "."},
            )
        try:
            restored = pouvoirs.undo_receipt(receipt)
        except OSError as exc:
            return ActionResult(False, f"Annulation interrompue : {exc}")
        return ActionResult(True, f"Rangement annulé : {restored} fichier(s) remis en place.", {"restored": restored})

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
        raw_perso = arguments.get("perso")
        if raw_perso is not None:
            if not isinstance(raw_perso, str):
                return ActionResult(False, "Le nom de l'image est invalide.")
            candidate = personal_wallpaper(raw_perso)
            if candidate is None:
                return ActionResult.refusal(
                    f"Image refusée : {raw_perso[:60]!r} n'est pas dans « Mes fonds »."
                )
            raw_path = candidate.name
        elif raw_name is not None:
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
