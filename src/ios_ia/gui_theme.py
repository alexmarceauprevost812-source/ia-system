"""Palette et formatage de l'interface graphique, sans dépendance à Tkinter."""

from __future__ import annotations

from typing import Any

COLORS = {
    "background": "#050505",
    "surface": "#11100F",
    "surface_alt": "#181512",
    "border": "#2B211A",
    "accent": "#FF7A00",
    "accent_light": "#FFB25B",
    "text": "#F5F2EE",
    "muted": "#A8A099",
    "ollama": "#87CEFA",
    "danger": "#FF5028",
}

# Fonds unis provisoires : les vraies images seront ajoutées ultérieurement.
TEMP_BACKGROUNDS = (
    ("Noir", "#050505"),
    ("Anthracite", "#151719"),
    ("Brun orange", "#1B1009"),
)

BRAIN_STYLES = {
    "claude": ("Claude", COLORS["accent"]),
    "ollama": ("Ollama", COLORS["ollama"]),
    "regles": ("Règles hors ligne", COLORS["muted"]),
    "hybride": ("Hybride", COLORS["accent_light"]),
    "service": ("Service", COLORS["accent_light"]),
    "inconnu": ("IA", COLORS["accent_light"]),
}


def brain_from_agent(agent) -> str:
    """Identifie le dernier cerveau actif sans dépendre de l'interface."""

    used = getattr(agent.planner, "last_used", None)
    if used:
        return used
    return {
        "ClaudePlanner": "claude",
        "OllamaPlanner": "ollama",
        "HybridPlanner": "hybride",
        "RuleBasedPlanner": "regles",
    }.get(type(agent.planner).__name__, "inconnu")


def brain_style(name: str | None) -> tuple[str, str]:
    return BRAIN_STYLES.get(name or "inconnu", BRAIN_STYLES["inconnu"])


def journal_rows(events: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Prépare les événements récents, du plus récent au plus ancien."""

    rows = []
    for event in reversed(events):
        timestamp = str(event.get("timestamp", ""))
        arguments = event.get("arguments", {})
        detail = arguments.get("name") or arguments.get("path") or ""
        rows.append(
            {
                "time": timestamp[11:19] if len(timestamp) >= 19 else "—",
                "action": {
                    "open_application": "ouvrir",
                    "show_settings": "réglages",
                    "list_files": "fichiers",
                }.get(event.get("action"), event.get("action", "inconnue")),
                "detail": detail,
                "status": event.get("status", "inconnu"),
                "brain": event.get("brain", "inconnu"),
            }
        )
    return rows
