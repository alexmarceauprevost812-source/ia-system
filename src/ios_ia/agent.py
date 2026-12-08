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
        self.untrusted = False   # nouvelle conversation : le contenu pas fiable est oublié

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

    @staticmethod
    def _stopped() -> ActionResult:
        return ActionResult(True, "Arrêté : rien n'a été fait.", {"cancelled": True})

    def _look(self, request, confirm, go_on) -> ActionResult:
        """La vue : la capture approuvée part à Claude, puis elle est effacée."""
        from . import vue

        result = self.service.dispatch(request, confirm=confirm, brain=self._brain_name())
        image = result.data.get("capture")
        if not image:
            return result
        self.untrusted = True          # ce qui est à l'écran n'est pas l'utilisateur
        try:
            if not go_on():
                return self._stopped()
            look = getattr(self.planner, "look", None)
            if not callable(look):
                return ActionResult(False, "La vue demande le cerveau Claude.")
            answer = look(image, result.data.get("question", ""))
            return ActionResult(True, "👁️ " + vue.plain(answer), {"vue": True})
        except PlanningError as exc:
            return ActionResult(False, f"Claude n'a pas pu regarder l'écran : {exc}")
        finally:
            vue.forget(image)

    def handle(self, text: str, confirm=None, should_continue=None) -> ActionResult:
        """should_continue : vérifié APRÈS la réflexion de l'IA et AVANT toute action.
        Si la personne a cliqué « Arrêter » entre les deux, rien n'est fait."""
        go_on = should_continue or (lambda: True)
        from .magie import untrusted_message

        # Règle du trio mortel : une fois du contenu pas fiable dans la conversation, ça reste
        # marqué jusqu'à « Nouvelle conversation ». C'est l'agent qui le sait, pas l'IA.
        if untrusted_message(text):
            self.untrusted = True
        try:
            request = self.planner.plan(text)
            if not go_on():
                return self._stopped()
            if request.name == "look_screen":
                return self._look(request, confirm, go_on)
            if request.name in {"run_command", "run_plan"}:
                result = self.service.dispatch(request, confirm=confirm, brain=self._brain_name(),
                                               untrusted=getattr(self, "untrusted", False))
                if result.data.get("contenu_externe"):
                    self.untrusted = True
                return result
            return self.service.dispatch(
                request, confirm=confirm, brain=self._brain_name()
            )
        except PlanningError as exc:
            if not go_on():
                return self._stopped()
            result = self.service.dispatch(
                self.fallback.plan(text), confirm=confirm, brain="regles"
            )
            result.warning = str(exc)
            return result
