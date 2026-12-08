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

def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def apply_user_theme(theme: str) -> None:
    """Remplace l'accent orange par la couleur du thème choisi par l'utilisateur.

    À appeler avant de construire les fenêtres. Claude garde la couleur
    d'accent du thème ; Ollama reste toujours en bleu ciel.
    """

    from .apparence import DEFAULT_THEME, THEMES

    colors = THEMES.get(theme, THEMES[DEFAULT_THEME])
    COLORS["accent"] = _hex(colors["accent"])
    COLORS["accent_light"] = _hex(colors["light"])
    BRAIN_STYLES["claude"] = ("Claude", COLORS["accent"])
    for name in ("hybride", "service", "inconnu"):
        BRAIN_STYLES[name] = (BRAIN_STYLES[name][0], COLORS["accent_light"])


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


def _local_time(timestamp: str) -> str:
    """Le journal est en temps universel ; l'interface affiche l'heure locale (HH:MM)."""

    from datetime import datetime

    try:
        moment = datetime.fromisoformat(timestamp)
    except (TypeError, ValueError):
        return timestamp[11:16] if len(timestamp) >= 16 else "—"
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%H:%M")


def journal_rows(events: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Prépare les événements récents, du plus récent au plus ancien."""

    rows = []
    for event in reversed(events):
        timestamp = str(event.get("timestamp", ""))
        arguments = event.get("arguments", {})
        detail = (
            arguments.get("name") or arguments.get("path") or arguments.get("theme")
            or arguments.get("perso") or arguments.get("niveau") or ""
        )
        rows.append(
            {
                "time": _local_time(timestamp),
                "action": {
                    "open_application": "ouvrir",
                    "show_settings": "réglages",
                    "list_files": "fichiers",
                    "set_theme": "thème",
                    "set_wallpaper": "fond d'écran",
                    "system_status": "diagnostic",
                    "organize_downloads": "rangement",
                    "undo_organize": "annuler rangement",
                    "find_files": "recherche",
                    "biggest_files": "gros fichiers",
                    "open_folder": "ouvrir dossier",
                    "lexos_luminosite": "luminosité",
                    "lexos_capture": "capture",
                }.get(event.get("action"), event.get("action", "inconnue")),
                "detail": detail,
                "status": event.get("status", "inconnu"),
                "brain": event.get("brain", "inconnu"),
            }
        )
    return rows


# --- Bureau LexOS : accueil, horloge et boutons rapides ------------------------

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre")


def clock_text(now) -> str:
    """Horloge façon LexOS : « 08 h 15 »."""

    return f"{now.hour:02d} h {now.minute:02d}"


def greeting(now, name: str = "") -> str:
    """« Bon matin Alex · mardi 8 décembre »."""

    if now.hour < 12:
        salut = "Bon matin"
    elif now.hour < 18:
        salut = "Bon après-midi"
    else:
        salut = "Bonsoir"
    who = f" {name}" if name else ""
    return f"{salut}{who} · {JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]}"


# Boutons rapides : chaque bouton envoie une action précise au service, sans
# passer par l'IA (instantané, et ça marche même hors ligne). Le service applique
# les mêmes permissions et confirmations qu'une demande écrite.
QUICK_ACTIONS = (
    ("Claude", "open_application", {"name": "claude"}),
    ("Diagnostic", "system_status", {}),
    ("Gros fichiers", "biggest_files", {}),
    ("Ranger", "organize_downloads", {}),
    ("Annuler rangement", "undo_organize", {}),
    ("Capture", "lexos_capture", {}),
)


def typing_steps(text: str, max_seconds: float = 1.2, tick_ms: int = 16) -> list[int]:
    """Longueurs successives pour l'effet « écriture fluide » (jamais plus de ~1,2 s)."""

    if not text:
        return [0]
    ticks = max(1, int(max_seconds * 1000 / tick_ms))
    chunk = max(2, -(-len(text) // ticks))
    steps = list(range(chunk, len(text), chunk))
    return steps + [len(text)]


BUBBLE_STYLES = {
    # fond de bulle, bordure, couleur du titre
    "user": ("#24170B", "accent", "accent_light"),
    "claude": ("#140E08", "accent", "accent"),
    "ollama": ("#0A1418", "ollama", "ollama"),
    "regles": ("#121212", "border", "muted"),
    "hybride": ("#140E08", "accent_light", "accent_light"),
    "system": ("#0E0D0C", "border", "muted"),
    "error": ("#1A0A06", "danger", "danger"),
    "inconnu": ("#140E08", "accent_light", "accent_light"),
}


def bubble_colors(kind: str) -> tuple[str, str, str]:
    fill, border, title = BUBBLE_STYLES.get(kind, BUBBLE_STYLES["inconnu"])
    return fill, COLORS.get(border, border), COLORS.get(title, title)
