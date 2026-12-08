"""Terminal interactif guidé pour apprendre à utiliser l'IA."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable

from .agent import Agent
from .apparence import DEFAULT_THEME, THEMES
from .models import ActionRequest, ActionResult


def _enable_windows_colors() -> bool:
    """Active les codes couleur ANSI dans la console Windows (PowerShell, cmd)."""

    if os.name != "nt":
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except (AttributeError, OSError):
        return False


class Palette:
    """Couleurs du terminal, tirées de docs/DESIGN.md (noir et orange)."""

    def __init__(self, enabled: bool, theme: str = DEFAULT_THEME) -> None:
        self.enabled = enabled
        self.theme = theme

    def use_theme(self, theme: str) -> None:
        if theme in THEMES:
            self.theme = theme

    def _color(self, role: str) -> tuple[int, int, int]:
        return THEMES.get(self.theme, THEMES[DEFAULT_THEME])[role]

    @classmethod
    def auto(cls) -> Palette:
        wanted = (
            "NO_COLOR" not in os.environ
            and hasattr(sys.stdout, "isatty")
            and sys.stdout.isatty()
        )
        return cls(wanted and _enable_windows_colors())

    def _paint(self, text: str, rgb: tuple[int, int, int], bold: bool = False) -> str:
        if not self.enabled:
            return text
        red, green, blue = rgb
        weight = "\033[1m" if bold else ""
        return f"{weight}\033[38;2;{red};{green};{blue}m{text}\033[0m"

    def accent(self, text: str) -> str:  # orange #FF7A00 par défaut
        return self._paint(text, self._color("accent"), bold=True)

    def light(self, text: str) -> str:  # orange clair #FFB25B par défaut
        return self._paint(text, self._color("light"))

    def sky(self, text: str) -> str:  # bleu ciel, pour Ollama
        return self._paint(text, (135, 206, 250))

    def sky_muted(self, text: str) -> str:
        return self._paint(text, (90, 150, 190))

    def muted(self, text: str) -> str:  # couleur sombre du thème, pour les indications
        return self._paint(text, self._color("muted"))

    def warning(self, text: str) -> str:
        return self._paint(text, (255, 80, 40), bold=True)

    def prompt(self, text: str) -> str:
        """Invite orange ; le texte tapé par l'utilisateur s'affiche en orange clair."""

        if not self.enabled:
            return text
        ar, ag, ab = self._color("accent")
        lr, lg, lb = self._color("light")
        return f"\033[1m\033[38;2;{ar};{ag};{ab}m{text}\033[0m\033[38;2;{lr};{lg};{lb}m"

    def reset(self) -> str:
        return "\033[0m" if self.enabled else ""


class TerminalIA:
    """Session conversationnelle avec aide et confirmation des actions."""

    def __init__(
        self,
        agent: Agent,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
        palette: Palette | None = None,
    ) -> None:
        self.agent = agent
        self.input_fn = input_fn
        self.output_fn = output_fn
        if palette is None:
            interactive = input_fn is input and output_fn is print
            palette = Palette.auto() if interactive else Palette(False)
        self.palette = palette
        self._sync_theme()

    def _sync_theme(self) -> None:
        theme = self.agent.service.state().get("theme")
        if isinstance(theme, str):
            self.palette.use_theme(theme)

    def _ask(self, question: str) -> str:
        try:
            return self.input_fn(self.palette.prompt(question))
        finally:
            reset = self.palette.reset()
            if reset:
                sys.stdout.write(reset)
                sys.stdout.flush()

    def _show_welcome(self) -> None:
        p = self.palette
        self.output_fn(p.accent("ios-ia — Terminal IA"))
        self.output_fn(p.light("Parle naturellement à l’IA. Tape /aide pour être guidé."))
        self.output_fn(
            p.muted(
                "Exemples : « Bonjour », « Liste les fichiers », « Ouvre Firefox », "
                "« Mets le thème vert »."
            )
        )
        self._show_mode()

    def _show_help(self) -> None:
        self.output_fn(self.palette.light(
            "Aide du terminal IA\n"
            "• Écris une question ou une demande en langage naturel.\n"
            "• /etat : afficher le modèle et le mode de sécurité.\n"
            "• /nouveau : effacer le contexte de la conversation.\n"
            "• /journal : afficher les dernières actions système.\n"
            "• /permissions : afficher les permissions par action.\n"
            "• /mode : comprendre la simulation et l’exécution réelle.\n"
            "• /themes : voir les thèmes de couleur disponibles.\n"
            "• /quitter : fermer le terminal.\n\n"
            "Mets ios-ia à ton image : « mets le thème bleu ciel » ou\n"
            "« change mon fond d'écran pour lac.png » (image dans le dossier de travail).\n\n"
            "En mode simulation, rien n’est réellement modifié sur ton bureau.\n"
            "Avec --execute, le terminal demande ton autorisation avant chaque action réelle."
        ))

    def _show_mode(self) -> None:
        if self.agent.service.state().get("execute"):
            self.output_fn(self.palette.muted(
                "Mode : exécution réelle avec confirmation avant chaque action."
            ))
        else:
            self.output_fn(self.palette.muted(
                "Mode : simulation. Utilise ios-ia --execute pour les actions réelles."
            ))

    @staticmethod
    def describe(request: ActionRequest) -> str:
        if request.name == "open_application":
            return f"ouvrir {request.arguments.get('name', 'inconnue')}"
        if request.name == "set_wallpaper":
            target = (
                request.arguments.get("perso")
                or request.arguments.get("name")
                or request.arguments.get("path", "?")
            )
            return f"changer ton fond d'écran pour {target}"
        if request.name == "organize_downloads":
            text = "ranger ton dossier Téléchargements"
        elif request.name == "open_folder":
            text = f"ouvrir ton dossier {request.arguments.get('name', '?')}"
        elif request.name == "open_espace":
            text = f"ouvrir {request.arguments.get('name', '?')} de Mon espace"
        elif request.name == "run_command":
            text = "exécuter cette commande proposée par Claude"
        elif request.name == "look_screen":
            text = f"envoyer une capture de ton écran à Claude ({request.arguments.get('_image', '?')})"
        elif request.name == "undo_magic":
            text = "annuler la dernière commande"
        elif request.name == "run_plan":
            text = "exécuter ce plan proposé par Claude"
        elif request.name == "run_routine":
            text = f"lancer la routine « {request.arguments.get('name', '?')} »"
        elif request.name == "agenda_add":
            text = (f"ajouter « {request.arguments.get('titre', '?')} » à ton agenda "
                    f"({request.arguments.get('jour', "aujourd'hui")} {request.arguments.get('heure', '')})").rstrip()
        elif request.name == "use_connexion":
            text = f"lancer ta connexion « {request.arguments.get('name', '?')} »"
        elif request.name == "undo_organize":
            text = "annuler le dernier rangement de tes téléchargements"
        else:
            text = f"faire l'action {request.name}"
        apercu = request.arguments.get("_apercu")
        if request.name in {"run_command", "run_plan"} and isinstance(apercu, str):
            return f"{text} :\n{apercu}\n"
        return f"{text} ({apercu})" if isinstance(apercu, str) else text

    def _confirm(self, request: ActionRequest) -> bool:
        if request.name in {"run_command", "run_plan", "look_screen"}:
            from .magie import challenge_ok, signature_word

            defi = request.arguments.get("_defi") or signature_word(request.arguments.get("_couleur", "rouge"))
            if defi == "oui":
                how = "tape « oui » au complet"
            elif defi == "OUI":
                how = "tape « OUI » EN MAJUSCULES"
            else:
                how = f"retape le nom : {defi}"
            answer = self._ask(f"Claude veut {self.describe(request)}Pour autoriser, {how} (Entrée seule = refuser) : ")
            return challenge_ok(answer, defi)
        answer = self._ask(
            f"L’IA demande à {self.describe(request)}. Autoriser cette action ? [o/N] "
        )
        return answer.strip().lower() in {"o", "oui", "y", "yes"}

    def _print_result(self, result: ActionResult, brain: str | None = None) -> None:
        if result.warning:
            self.output_fn(self.palette.warning(f"Avertissement IA : {result.warning}"))
        if brain == "ollama":
            self.output_fn(self.palette.sky(result.message))
        else:
            self.output_fn(self.palette.light(result.message))

    def _show_journal(self) -> None:
        events = self.agent.service.recent_actions(10)
        if not events:
            self.output_fn(self.palette.muted("Aucune action système journalisée."))
            return
        verify = self.agent.service.verify_journal()
        if verify is not None:
            intact, explanation = verify
            paint = self.palette.muted if intact else self.palette.warning
            self.output_fn(paint(("✔ " if intact else "⚠ ") + explanation))
        for event in reversed(events):
            timestamp = str(event.get("timestamp", ""))[:19].replace("T", " ")
            action = event.get("action", "inconnue")
            status = event.get("status", "inconnu")
            arguments = event.get("arguments", {})
            detail = arguments.get("name") or arguments.get("path") or ""
            suffix = f" ({detail})" if detail else ""
            self.output_fn(
                self.palette.muted(f"{timestamp} · {action}{suffix} · {status}")
            )

    def _show_permissions(self) -> None:
        labels = {
            "allow": "autorisée",
            "confirm": "confirmation requise",
            "deny": "refusée",
        }
        for action, permission in self.agent.service.permissions().items():
            self.output_fn(
                self.palette.muted(f"{action} : {labels.get(permission, permission)}")
            )

    def _handle_command(self, command: str) -> bool:
        if command in {"/quitter", "/exit"}:
            return False
        if command == "/aide":
            self._show_help()
        elif command == "/etat":
            self._print_result(
                self.agent.service.dispatch(
                    ActionRequest("show_settings"), brain="terminal"
                )
            )
        elif command == "/journal":
            self._show_journal()
        elif command == "/permissions":
            self._show_permissions()
        elif command == "/nouveau":
            self.agent.reset()
            self.output_fn(self.palette.muted("Nouvelle conversation : le contexte a été effacé."))
        elif command == "/mode":
            self._show_mode()
        elif command in {"/themes", "/theme"}:
            current = self.palette.theme
            for name in THEMES:
                preview = Palette(self.palette.enabled, name).accent(f"■ {name}")
                marker = "  ← actuel" if name == current else ""
                self.output_fn(preview + self.palette.muted(marker))
        else:
            self.output_fn(self.palette.muted("Commande inconnue. Tape /aide pour voir les commandes."))
        return True

    def run(self) -> int:
        self._show_welcome()
        while True:
            try:
                self.output_fn("")
                text = self._ask("ios-ia > ").strip()
                if not text:
                    continue
                if text.startswith("/"):
                    if not self._handle_command(text):
                        break
                    continue
                result = self.agent.handle(text, confirm=self._confirm)
                if result.ok and "theme" in result.data:
                    self._sync_theme()
                used = getattr(self.agent.planner, "last_used", None)
                if result.warning:
                    used = None
                elif used is None:
                    used = {"OllamaPlanner": "ollama", "ClaudePlanner": "claude"}.get(
                        type(self.agent.planner).__name__
                    )
                if used == "ollama":
                    self.output_fn(self.palette.sky_muted("[cerveau : ollama]"))
                elif used:
                    self.output_fn(self.palette.muted(f"[cerveau : {used}]"))
                self._print_result(result, used)
            except KeyboardInterrupt:
                self.output_fn(self.palette.muted(
                    "\nInterruption. Tape /quitter pour fermer le terminal."
                ))
            except EOFError:
                self.output_fn(self.palette.muted("\nFin du terminal IA."))
                break
        return 0
