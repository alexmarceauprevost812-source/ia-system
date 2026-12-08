"""Orchestration de l'IA et du courtier d'actions."""

from __future__ import annotations

from .actions import ActionBroker
from .models import ActionRequest, ActionResult
from .planners import PlanningError, RuleBasedPlanner


class Agent:
    SIDE_EFFECT_ACTIONS = {"open_application"}

    def __init__(self, planner, broker: ActionBroker, fallback=None) -> None:
        self.planner = planner
        self.broker = broker
        self.fallback = fallback if fallback is not None else RuleBasedPlanner()

    def reset(self) -> None:
        """Efface le contexte du fournisseur actif, s'il en conserve un."""

        reset = getattr(self.planner, "reset", None)
        if callable(reset):
            reset()

    def _dispatch(self, request: ActionRequest, confirm=None) -> ActionResult:
        needs_confirmation = (
            confirm is not None
            and self.broker.execute
            and request.name in self.SIDE_EFFECT_ACTIONS
        )
        if needs_confirmation and not confirm(request):
            return ActionResult(
                True,
                "Action annulée : aucune application n’a été ouverte.",
                {"cancelled": True},
            )
        return self.broker.dispatch(request)

    def handle(self, text: str, confirm=None) -> ActionResult:
        try:
            request = self.planner.plan(text)
            return self._dispatch(request, confirm)
        except PlanningError as exc:
            result = self._dispatch(self.fallback.plan(text), confirm)
            result.warning = str(exc)
            return result
