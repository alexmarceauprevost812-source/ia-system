"""Routines : une phrase, plusieurs pouvoirs, une seule permission.

« mode travail », « mode jeu »… Chaque routine est une courte liste d'actions
qui EXISTENT déjà dans ios-ia (aucun pouvoir nouveau, aucune commande libre).
Le service montre toute la liste et demande ta permission une fois pour le
groupe ; une action interdite dans tes permissions est sautée, jamais forcée.

Tes routines sont dans routines.json (dossier de configuration d'ios-ia) :
tu peux en changer, en ajouter, en enlever.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .apparence import default_config_dir
from .models import ActionRequest

MAX_STEPS = 8

DEFAULT_ROUTINES: dict[str, dict] = {
    "travail": {
        "description": "Thème orange, terminal et navigateur ouverts, l'agenda du jour",
        "etapes": [
            {"action": "set_theme", "arguments": {"theme": "orange"}},
            {"action": "open_application", "arguments": {"name": "terminal"}},
            {"action": "open_application", "arguments": {"name": "firefox"}},
            {"action": "agenda_list", "arguments": {"jour": "aujourd'hui"}},
        ],
    },
    "jeu": {
        "description": "Thème rouge, fond écran cathodique, et l'état de l'ordi avant de jouer",
        "etapes": [
            {"action": "set_theme", "arguments": {"theme": "rouge"}},
            {"action": "set_wallpaper", "arguments": {"name": "lexos-crt"}},
            {"action": "system_status", "arguments": {}},
        ],
    },
    "detente": {
        "description": "Thème violet et la musique",
        "etapes": [
            {"action": "set_theme", "arguments": {"theme": "violet"}},
            {"action": "open_application", "arguments": {"name": "musique"}},
        ],
    },
    "menage": {
        "description": "Les plus gros fichiers, puis ranger les téléchargements",
        "etapes": [
            {"action": "biggest_files", "arguments": {}},
            {"action": "organize_downloads", "arguments": {}},
        ],
    },
}


def routines_path() -> Path:
    return default_config_dir() / "routines.json"


def _slug(name: str) -> str:
    import unicodedata

    text = unicodedata.normalize("NFKD", name.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def load_routines(path: Path | None = None) -> dict[str, dict]:
    """Les routines de l'utilisateur ; le fichier est créé avec les exemples s'il manque."""

    path = path or routines_path()
    if not path.is_file():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(DEFAULT_ROUTINES, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        return {k: dict(v) for k, v in DEFAULT_ROUTINES.items()}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {(_slug(k)): v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def find_routine(name: str, path: Path | None = None) -> tuple[str, dict] | None:
    if not isinstance(name, str):
        return None
    wanted = _slug(name.replace("mode ", "").replace("routine ", ""))
    for key, routine in load_routines(path).items():
        if key == wanted:
            return key, routine
    return None


def steps_of(routine: dict, known_actions: set[str]) -> list[ActionRequest] | str:
    """Les étapes validées, ou un message d'erreur. Jamais de routine dans une routine."""

    raw = routine.get("etapes")
    if not isinstance(raw, list) or not raw:
        return "Cette routine n'a pas d'étapes."
    if len(raw) > MAX_STEPS:
        return f"Une routine a au plus {MAX_STEPS} étapes."
    steps = []
    for step in raw:
        if not isinstance(step, dict):
            return "Étape de routine invalide."
        action, arguments = step.get("action"), step.get("arguments", {})
        if action == "run_routine" or action not in known_actions:
            return f"Étape refusée : {action!r} n'est pas un pouvoir d'ios-ia."
        if not isinstance(arguments, dict):
            return f"Arguments invalides pour {action}."
        steps.append(ActionRequest(action, dict(arguments)))
    return steps


def describe(key: str, routine: dict, steps: list[ActionRequest]) -> str:
    labels = {
        "set_theme": lambda a: f"thème {a.get('theme')}",
        "set_wallpaper": lambda a: f"fond {a.get('name') or a.get('perso') or a.get('path')}",
        "open_application": lambda a: f"ouvrir {a.get('name')}",
        "agenda_list": lambda a: f"agenda de {a.get('jour', 'aujourd’hui')}",
        "system_status": lambda a: "état de l'ordi",
        "biggest_files": lambda a: "plus gros fichiers",
        "organize_downloads": lambda a: "ranger les téléchargements",
        "open_folder": lambda a: f"ouvrir le dossier {a.get('name')}",
    }
    parts = [labels.get(s.name, lambda a, n=s.name: n)(s.arguments) for s in steps]
    return f"routine « {key} » : " + " · ".join(parts)
