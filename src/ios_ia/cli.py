"""Interface en ligne de commande et terminal interactif ios-ia."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .agent import Agent
from .models import ActionRequest
from .planners import ClaudePlanner, HybridPlanner, OllamaPlanner, RuleBasedPlanner
from .service_client import ServiceClient, ServiceError
from .terminal import TerminalIA


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ios-ia",
        description="Agent système open source avec IA locale par défaut.",
    )
    parser.add_argument("request", nargs="*", help="demande en langage naturel")
    parser.add_argument(
        "--provider",
        choices=("ollama", "claude", "hybride", "regles"),
        default=os.getenv("IOS_IA_PROVIDER", "ollama"),
        help=(
            "moteur d'intentions (défaut : ollama). 'hybride' essaie Claude, "
            "puis Ollama, puis les règles hors ligne"
        ),
    )
    parser.add_argument(
        "--model",
        default=os.getenv("IOS_IA_MODEL", "llama3.2:3b"),
        help="modèle Ollama à utiliser",
    )
    parser.add_argument(
        "--ollama-url",
        default=os.getenv("IOS_IA_OLLAMA_URL", "http://127.0.0.1:11434"),
        help="adresse du serveur Ollama",
    )
    parser.add_argument(
        "--claude-model",
        default=os.getenv("IOS_IA_CLAUDE_MODEL", "sonnet"),
        help="modèle Claude à utiliser via 'claude -p' (défaut : sonnet)",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="autoriser les ouvertures d'applications réelles",
    )
    parser.add_argument(
        "--journal",
        default=os.getenv("IOS_IA_JOURNAL"),
        help="fichier JSONL du journal des actions, ou :memory:",
    )
    parser.add_argument(
        "--permissions",
        default=os.getenv("IOS_IA_PERMISSIONS"),
        help="fichier JSON des permissions, créé avec les défauts si absent",
    )
    parser.add_argument(
        "--installer-bureau",
        action="store_true",
        help="Linux : ajouter ios-ia au menu et au dock, avec son icône",
    )
    parser.add_argument(
        "--demarrage-auto",
        action="store_true",
        help="avec --installer-bureau : lancer ios-ia à l'ouverture de la session",
    )
    parser.add_argument(
        "--ilot",
        action="store_true",
        help="avec --installer-bureau : la pastille ios-ia en haut au centre de l'écran, à chaque session",
    )
    parser.add_argument(
        "--desinstaller-bureau",
        action="store_true",
        help="Linux : retirer ios-ia du menu, du dock et du démarrage",
    )
    parser.add_argument(
        "--mode-magique",
        choices=("oui", "non"),
        help="activer ou désactiver le mode magique : Claude propose de vraies commandes, "
             "que tu valides une à une",
    )
    parser.add_argument(
        "--maj-permissions",
        action="store_true",
        help="ajouter à permissions.json les nouvelles actions d'ios-ia (sans changer tes réglages)",
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def create_planner(args: argparse.Namespace):
    ollama = OllamaPlanner(model=args.model, base_url=args.ollama_url)
    claude = ClaudePlanner(model=args.claude_model)
    if args.provider == "regles":
        return RuleBasedPlanner()
    if args.provider == "claude":
        return claude
    if args.provider == "hybride":
        return HybridPlanner([claude, ollama])
    return ollama


def model_label(args: argparse.Namespace) -> str | None:
    if args.provider == "ollama":
        return args.model
    if args.provider == "claude":
        return args.claude_model
    if args.provider == "hybride":
        return f"{args.claude_model} (Claude) → {args.model} (Ollama)"
    return None


def create_agent(args: argparse.Namespace) -> Agent:
    planner = create_planner(args)
    service = ServiceClient(
        execute=args.execute,
        journal=args.journal,
        permissions=args.permissions,
        provider=args.provider,
        model=model_label(args),
    )
    return Agent(planner=planner, service=service)


def confirm_action(request: ActionRequest) -> bool:
    """Confirmation pour une demande unique lancée avec --execute."""

    try:
        answer = input(
            f"L’IA demande à {TerminalIA.describe(request)}. "
            "Autoriser cette action ? [o/N] "
        )
    except EOFError:
        return False
    return answer.strip().lower() in {"o", "oui", "y", "yes"}


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.installer_bureau or args.desinstaller_bureau:
        from . import bureau

        if os.name == "nt":
            print("Sous Windows, utilise les raccourcis ios-ia.bat ou ios-ia-bureau.exe.")
            return 1
        if args.desinstaller_bureau:
            removed = bureau.uninstall()
            print(f"ios-ia retiré du bureau ({len(removed)} fichier(s) enlevé(s)).")
            return 0
        bureau.install(autostart=args.demarrage_auto)
        print("ios-ia est dans ton menu d'applications (catégorie Système), avec son icône.")
        print("Tu peux maintenant l'épingler à ton dock.")
        if args.demarrage_auto:
            print("Il va aussi s'ouvrir tout seul à chaque démarrage de ta session.")
        if getattr(args, "ilot", False):
            bureau.install_ilot()
            print("La pastille ios-ia apparaîtra en haut au centre de l'écran à chaque session.")
            print("Pour la voir tout de suite : ios-ia-gui --ilot &")
        return 0
    if getattr(args, "mode_magique", None):
        from .permissions import PermissionPolicy

        PermissionPolicy.add_missing_defaults(args.permissions)
        path = PermissionPolicy.set_permission("run_command", "confirm" if args.mode_magique == "oui" else "deny",
                                               args.permissions)
        if args.mode_magique == "oui":
            print("Mode magique activé : Claude pourra proposer des commandes ; chacune te sera montrée")
            print("et ne s'exécutera qu'avec ta signature : « oui » (🟢 🟠) ou « OUI » en majuscules (🔴).")
            print("Les commandes ⛔ (sudo, disques, code caché, secrets, effacer en masse) restent refusées.")
        else:
            print("Mode magique désactivé : ios-ia garde seulement ses pouvoirs connus.")
        print(f"({path})")
        return 0
    if args.maj_permissions:
        from .permissions import DEFAULT_PERMISSIONS, PermissionPolicy

        try:
            added = PermissionPolicy.add_missing_defaults(args.permissions)
        except ValueError as exc:
            print(f"Impossible de mettre à jour les permissions : {exc}", file=sys.stderr)
            return 1
        if not added:
            print("Tes permissions sont déjà à jour : aucune nouvelle action.")
        else:
            labels = {"allow": "autorisée", "confirm": "confirmation requise", "deny": "refusée"}
            print("Nouvelles actions ajoutées à permissions.json :")
            for action in added:
                print(f"  • {action} : {labels[DEFAULT_PERMISSIONS[action].value]}")
            print("Tes réglages existants n'ont pas été modifiés.")
        return 0
    try:
        agent = create_agent(args)
    except ServiceError as exc:
        print(f"Impossible d'utiliser le service système : {exc}", file=sys.stderr)
        return 1
    try:
        if not args.request:
            return TerminalIA(agent).run()
        text = " ".join(args.request).strip()
        if not text:
            parser.error("la demande ne peut pas être vide")
        result = agent.handle(text, confirm=confirm_action if args.execute else None)
        used = getattr(agent.planner, "last_used", None)
        if used and not result.warning:
            print(f"[cerveau : {used}]", file=sys.stderr)
        if result.warning:
            print(f"Avertissement IA : {result.warning}", file=sys.stderr)
        print(result.message)
        return 0 if result.ok else 1
    finally:
        agent.close()
