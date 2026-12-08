"""Terminal interactif guidé pour apprendre à utiliser l'IA."""

from __future__ import annotations

from collections.abc import Callable

from .agent import Agent
from .models import ActionRequest, ActionResult


class TerminalIA:
    """Session conversationnelle avec aide et confirmation des actions."""

    def __init__(
        self,
        agent: Agent,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
    ) -> None:
        self.agent = agent
        self.input_fn = input_fn
        self.output_fn = output_fn

    def _show_welcome(self) -> None:
        self.output_fn("ios-ia — Terminal IA")
        self.output_fn("Parle naturellement à l’IA. Tape /aide pour être guidé.")
        self.output_fn("Exemples : « Bonjour », « Liste les fichiers », « Ouvre Firefox ».")
        self._show_mode()

    def _show_help(self) -> None:
        self.output_fn(
            "Aide du terminal IA\n"
            "• Écris une question ou une demande en langage naturel.\n"
            "• /etat : afficher le modèle et le mode de sécurité.\n"
            "• /nouveau : effacer le contexte de la conversation.\n"
            "• /mode : comprendre la simulation et l’exécution réelle.\n"
            "• /quitter : fermer le terminal.\n\n"
            "En mode simulation, aucune application n’est réellement ouverte.\n"
            "Avec --execute, le terminal demande ton autorisation avant chaque ouverture."
        )

    def _show_mode(self) -> None:
        if self.agent.broker.execute:
            self.output_fn("Mode : exécution réelle avec confirmation avant chaque action.")
        else:
            self.output_fn("Mode : simulation. Utilise ios-ia --execute pour les actions réelles.")

    def _confirm(self, request: ActionRequest) -> bool:
        application = request.arguments.get("name", "inconnue")
        answer = self.input_fn(
            f"L’IA demande à ouvrir {application}. Autoriser cette action ? [o/N] "
        )
        return answer.strip().lower() in {"o", "oui", "y", "yes"}

    def _print_result(self, result: ActionResult) -> None:
        if result.warning:
            self.output_fn(f"Avertissement IA : {result.warning}")
        self.output_fn(result.message)

    def _handle_command(self, command: str) -> bool:
        if command in {"/quitter", "/exit"}:
            return False
        if command == "/aide":
            self._show_help()
        elif command == "/etat":
            self._print_result(
                self.agent.broker.dispatch(ActionRequest("show_settings"))
            )
        elif command == "/nouveau":
            self.agent.reset()
            self.output_fn("Nouvelle conversation : le contexte a été effacé.")
        elif command == "/mode":
            self._show_mode()
        else:
            self.output_fn("Commande inconnue. Tape /aide pour voir les commandes.")
        return True

    def run(self) -> int:
        self._show_welcome()
        while True:
            try:
                text = self.input_fn("\nios-ia > ").strip()
                if not text:
                    continue
                if text.startswith("/"):
                    if not self._handle_command(text):
                        break
                    continue
                result = self.agent.handle(text, confirm=self._confirm)
                used = getattr(self.agent.planner, "last_used", None)
                if used and not result.warning:
                    self.output_fn(f"[cerveau : {used}]")
                self._print_result(result)
            except KeyboardInterrupt:
                self.output_fn("\nInterruption. Tape /quitter pour fermer le terminal.")
            except EOFError:
                self.output_fn("\nFin du terminal IA.")
                break
        return 0
