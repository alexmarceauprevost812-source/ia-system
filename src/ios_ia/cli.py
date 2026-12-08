"""Interface en ligne de commande et terminal interactif ios-ia."""

from __future__ import annotations

import argparse
import os
import sys

from . import __version__
from .actions import ActionBroker
from .agent import Agent
from .planners import OllamaPlanner, RuleBasedPlanner
from .terminal import TerminalIA


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ios-ia",
        description="Agent système open source avec IA locale par défaut.",
    )
    parser.add_argument("request", nargs="*", help="demande en langage naturel")
    parser.add_argument(
        "--provider",
        choices=("ollama", "regles"),
        default=os.getenv("IOS_IA_PROVIDER", "ollama"),
        help="moteur d'intentions (défaut : ollama)",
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
        "--execute",
        action="store_true",
        help="autoriser les ouvertures d'applications réelles",
    )
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def create_agent(args: argparse.Namespace) -> Agent:
    planner = (
        RuleBasedPlanner()
        if args.provider == "regles"
        else OllamaPlanner(model=args.model, base_url=args.ollama_url)
    )
    broker = ActionBroker(
        execute=args.execute, provider=args.provider, model=args.model
    )
    return Agent(planner=planner, broker=broker)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.request:
        return TerminalIA(create_agent(args)).run()
    text = " ".join(args.request).strip()
    if not text:
        parser.error("la demande ne peut pas être vide")
    result = create_agent(args).handle(text)
    if result.warning:
        print(f"Avertissement IA : {result.warning}", file=sys.stderr)
    print(result.message)
    return 0 if result.ok else 1
