"""Orchestration de l'IA et du courtier d'actions."""

from __future__ import annotations

from .actions import ActionBroker
from .models import ActionResult
from .planners import PlanningError, RuleBasedPlanner


class Agent:
    def __init__(self, planner, broker: ActionBroker, fallback=None) -> None:
        self.planner = planner
        self.broker = broker
        self.fallback = fallback if fallback is not None else RuleBasedPlanner()

    def handle(self, text: str) -> ActionResult:
        try:
            request = self.planner.plan(text)
            return self.broker.dispatch(request)
        except PlanningError as exc:
            result = self.broker.dispatch(self.fallback.plan(text))
            result.warning = str(exc)
            return result
