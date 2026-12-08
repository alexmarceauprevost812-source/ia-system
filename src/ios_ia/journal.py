"""Journal des actions sans conservation du contenu des conversations."""

from __future__ import annotations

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


class ActionJournal:
    """Journal JSONL append-only, avec accès en lecture aux derniers événements."""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path).expanduser()
        self._lock = threading.Lock()

    def append(self, event: dict[str, Any]) -> None:
        line = json.dumps(event, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="") as stream:
                stream.write(line)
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
