"""Journal des actions sans conservation du contenu des conversations."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


def default_journal_path() -> Path:
    """Retourne un emplacement d'état utilisateur, sans le créer."""

    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    else:
        base = Path(os.getenv("XDG_STATE_HOME", Path.home() / ".local" / "state"))
    return base / "ios-ia" / "actions.jsonl"


def journal_from_path(path: str | Path | None):
    """Crée un journal fichier, ou un journal mémoire avec `:memory:`."""

    if path is not None and str(path) == ":memory:":
        return MemoryJournal()
    return ActionJournal(Path(path) if path else default_journal_path())


def safe_arguments(action: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Conserve uniquement les arguments utiles à un audit non sensible."""

    if action == "open_application":
        name = arguments.get("name")
        return {"name": name[:80]} if isinstance(name, str) else {}
    if action == "set_theme":
        theme = arguments.get("theme")
        return {"theme": theme[:40]} if isinstance(theme, str) else {}
    if action == "lexos_luminosite" and isinstance(arguments.get("niveau"), int):
        return {"niveau": arguments["niveau"]}
    if action == "run_plan" and isinstance(arguments.get("etapes"), list):
        return {"commandes": [str(e.get("commande", ""))[:200] for e in arguments["etapes"][:6]
                              if isinstance(e, dict)]}
    if action == "run_command" and isinstance(arguments.get("commande"), str):
        # La commande exacte est gardée pour l'audit (pas l'explication de l'IA).
        return {"commande": arguments["commande"][:300]}
    if action == "run_routine" and isinstance(arguments.get("name"), str):
        return {"name": arguments["name"][:40]}
    if action == "use_connexion" and isinstance(arguments.get("name"), str):
        return {"name": arguments["name"][:60]}
    # open_espace : le nom du fichier peut être personnel, il n'est pas gardé.
    if action == "open_folder" and isinstance(arguments.get("name"), str):
        return {"name": arguments["name"][:40]}
    # find_files : la recherche ressemble à une conversation, elle n'est pas gardée.
    if action == "set_wallpaper" and isinstance(arguments.get("perso"), str):
        return {"perso": arguments["perso"][:80]}
    if action == "set_wallpaper" and isinstance(arguments.get("name"), str):
        return {"name": arguments["name"][:40]}
    if action in {"list_files", "set_wallpaper"}:
        path = arguments.get("path", ".")
        return {"path": path[:200]} if isinstance(path, str) else {}
    return {}


def build_event(
    action: str,
    arguments: dict[str, Any],
    decision: str,
    status: str,
    ok: bool,
    brain: str | None,
) -> dict[str, Any]:
    return {
        "id": uuid4().hex,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": action,
        "arguments": safe_arguments(action, arguments),
        "decision": decision,
        "status": status,
        "ok": ok,
        "brain": brain or "inconnu",
    }


class MemoryJournal:
    """Journal volatile utilisé par défaut dans les tests et objets intégrés."""

    def __init__(self, max_events: int = 1000) -> None:
        self.max_events = max_events
        self._events: list[dict[str, Any]] = []

    def append(self, event: dict[str, Any]) -> None:
        self._events.append(event)
        self._events = self._events[-self.max_events :]

    def recent(self, limit: int = 10) -> list[dict[str, Any]]:
        if limit <= 0:
            return []
        return list(self._events[-limit:])


GENESIS = "0" * 64


def event_hash(previous: str, event: dict[str, Any]) -> str:
    """Empreinte d'un événement, liée à l'empreinte de l'événement précédent."""

    body = {key: value for key, value in event.items() if key not in {"prev", "hash"}}
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256((previous + canonical).encode("utf-8")).hexdigest()


class ActionJournal:
    """Journal JSONL en ajout seulement, chaîné et de taille limitée.

    Chaque ligne contient l'empreinte de la ligne précédente : modifier,
    supprimer ou insérer une ligne en cachette brise la chaîne, et
    ``verify()`` le détecte. Quand le fichier dépasse ``max_bytes``, il est
    renommé en ``actions.1.jsonl`` (l'ancienne archive est remplacée).
    """

    def __init__(self, path: Path | str, max_bytes: int = 1_000_000) -> None:
        self.path = Path(path).expanduser()
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._last_hash: str | None = None

    @property
    def archive_path(self) -> Path:
        return self.path.with_name(self.path.stem + ".1" + self.path.suffix)

    def _read_last_hash(self) -> str:
        for candidate in (self.path, self.archive_path):
            if not candidate.exists():
                continue
            last = None
            with candidate.open("r", encoding="utf-8") as stream:
                for line in stream:
                    if line.strip():
                        last = line
            if last:
                try:
                    value = json.loads(last).get("hash")
                except (json.JSONDecodeError, AttributeError):
                    value = None
                if isinstance(value, str):
                    return value
        return GENESIS

    def _rotate_if_needed(self) -> None:
        try:
            if self.path.stat().st_size >= self.max_bytes:
                os.replace(self.path, self.archive_path)
        except FileNotFoundError:
            pass

    def append(self, event: dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self._last_hash is None:
                self._last_hash = self._read_last_hash()
            self._rotate_if_needed()
            chained = dict(event)
            chained["prev"] = self._last_hash
            chained["hash"] = event_hash(self._last_hash, chained)
            line = json.dumps(chained, ensure_ascii=False, separators=(",", ":")) + "\n"
            with self.path.open("a", encoding="utf-8", newline="") as stream:
                stream.write(line)
            self._last_hash = chained["hash"]
            try:
                self.path.chmod(0o600)
            except OSError:
                pass

    def recent(self, limit: int = 10) -> list[dict[str, Any]]:
        if limit <= 0 or not self.path.exists():
            return []
        events: list[dict[str, Any]] = []
        with self._lock, self.path.open("r", encoding="utf-8") as stream:
            for line in stream:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(event, dict):
                    events.append(event)
        return events[-limit:]

    def verify(self) -> tuple[bool, str]:
        """Vérifie la chaîne du fichier courant. Retourne (intact, explication)."""

        if not self.path.exists():
            return True, "Journal vide."
        previous: str | None = None
        count = 0
        with self._lock, self.path.open("r", encoding="utf-8") as stream:
            for number, line in enumerate(stream, start=1):
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    return False, f"Ligne {number} illisible : le journal a été modifié."
                if "hash" not in event:
                    previous = None  # Ancien format, avant la signature : ignoré.
                    continue
                if previous is not None and event.get("prev") != previous:
                    return False, f"Ligne {number} : la chaîne est brisée (ligne retirée ou ajoutée)."
                if event_hash(str(event.get("prev", "")), event) != event["hash"]:
                    return False, f"Ligne {number} : le contenu a été modifié."
                previous = event["hash"]
                count += 1
        return True, f"Journal intact : {count} action(s) signée(s) vérifiée(s)."
