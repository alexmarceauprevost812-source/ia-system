"""Modèles de données échangés entre l'IA et le système."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ActionRequest:
    """Une intention structurée proposée par un planificateur."""

    name: str
    arguments: dict[str, Any] = field(default_factory=dict)


@dataclass
class ActionResult:
    """Résultat lisible et structuré d'une action contrôlée."""

    ok: bool
    message: str
    data: dict[str, Any] = field(default_factory=dict)
    warning: str | None = None

    @classmethod
    def refusal(cls, message: str) -> "ActionResult":
        """Refus de sécurité, reconnu par un drapeau et non par le texte du message."""

        return cls(False, message, {"refused": True})
