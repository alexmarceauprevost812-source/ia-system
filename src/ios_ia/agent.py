"""Orchestration de l'IA, volontairement privée de tout courtier d'actions."""

from __future__ import annotations

from .models import ActionResult
from .planners import PlanningError, RuleBasedPlanner


class Agent:
    """Produit des intentions et les transmet à un service injecté.

    En utilisation normale, ``service`` est un ``ServiceClient`` : l'IA et son
    orchestrateur ne possèdent ni ``ActionBroker`` ni ``SystemService`` local.
    """

    def __init__(self, planner, service, fallback=None) -> None:
        self.planner = planner
        self.service = service
        self.fallback = fallback if fallback is not None else RuleBasedPlanner()

    def reset(self) -> None:
        """Efface le contexte du fournisseur actif, s'il en conserve un."""

        reset = getattr(self.planner, "reset", None)
        if callable(reset):
            reset()

    def close(self) -> None:
        close = getattr(self.service, "close", None)
        if callable(close):
            close()

    def _brain_name(self) -> str:
        used = getattr(self.planner, "last_used", None)
        if used:
            return used
        return {
            "OllamaPlanner": "ollama",
            "ClaudePlanner": "claude",
            "RuleBasedPlanner": "regles",
        }.get(type(self.planner).__name__, "inconnu")

    def handle(self, text: str, confirm=None) -> ActionResult:
        try:
            request = self.planner.plan(text)
            return self.service.dispatch(
                request, confirm=confirm, brain=self._brain_name()
            )
        except PlanningError as exc:
            result = self.service.dispatch(
                self.fallback.plan(text), confirm=confirm, brain="regles"
            )
            result.warning = str(exc)
            return result
