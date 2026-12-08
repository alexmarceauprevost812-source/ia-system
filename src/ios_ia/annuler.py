"""Le vrai « Annuler » du mode magique.

Avant une commande qui modifie (🟠 / 🔴), ios-ia fait une copie de sécurité de ce qu'elle
touche. « Annuler » remet tout comme avant :
* ce qui existait est remis dans son état d'avant ;
* ce qui n'existait pas (créé par la commande) part à la corbeille ;
* la version « d'après » part aussi à la corbeille : même l'annulation se rattrape.
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

MAX_BYTES = 300 * 1024 * 1024      # au-delà, trop gros pour une copie : pas annulable
KEEP = 10                          # on garde les 10 dernières copies
VALID_MINUTES = 60 * 24            # une copie sert pendant 24 h


def _root() -> Path:
    from .permissions import default_config_dir

    folder = default_config_dir() / "annuler"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _size(path: Path, budget: int) -> int:
    if path.is_file():
        return path.stat().st_size
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file() and not item.is_symlink():
                total += item.stat().st_size
        except OSError:
            continue
        if total > budget:
            break
    return total


def paths_from(commands: list[str]) -> list[Path]:
    """Les chemins précis écrits dans les commandes (absolus ou ~), sans doublon."""
    import os

    from .magie import touched_paths

    found: list[Path] = []
    for command in commands:
        for raw in touched_paths(command):
            path = Path(os.path.expanduser(raw))
            if path.is_absolute() and path not in found:
                found.append(path)
    return found


def prepare(paths: list[Path], label: str) -> str | None:
    """Copie de sécurité AVANT la commande. Retourne un identifiant, ou None si pas annulable."""
    if not paths:
        return None
    budget = MAX_BYTES
    for path in paths:
        if path.exists():
            budget -= _size(path, budget + 1)
            if budget < 0:
                return None
    ident = time.strftime("%Y%m%d-%H%M%S") + f"-{int(time.time() * 1000) % 1000:03d}"
    folder = _root() / ident
    folder.mkdir(parents=True, exist_ok=True)
    entries = []
    for number, path in enumerate(paths):
        entry = {"chemin": str(path), "existait": path.exists(), "copie": None}
        if path.exists():
            copy = folder / f"{number}-{path.name or 'racine'}"
            try:
                if path.is_dir():
                    shutil.copytree(path, copy, symlinks=True)
                else:
                    shutil.copy2(path, copy)
                entry["copie"] = copy.name
            except OSError:
                shutil.rmtree(folder, ignore_errors=True)
                return None
        entries.append(entry)
    (folder / "manifeste.json").write_text(
        json.dumps({"quand": time.time(), "quoi": label[:200], "chemins": entries, "fait": False},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    _purge()
    return ident


def _purge() -> None:
    folders = sorted((p for p in _root().iterdir() if p.is_dir()), key=lambda p: p.name)
    for old in folders[:-KEEP]:
        shutil.rmtree(old, ignore_errors=True)


def last() -> str | None:
    """La dernière action encore annulable."""
    for folder in sorted((p for p in _root().iterdir() if p.is_dir()), key=lambda p: p.name, reverse=True):
        info = _manifest(folder.name)
        if info and not info.get("fait") and time.time() - info.get("quand", 0) < VALID_MINUTES * 60:
            return folder.name
    return None


def _manifest(ident: str) -> dict | None:
    if not isinstance(ident, str) or "/" in ident or "\\" in ident or ident.startswith("."):
        return None
    try:
        return json.loads((_root() / ident / "manifeste.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def describe(ident: str) -> str | None:
    info = _manifest(ident)
    if not info:
        return None
    names = ", ".join(Path(e["chemin"]).name for e in info["chemins"][:4])
    return f"{info.get('quoi', 'la dernière commande')} → remettre comme avant : {names}"


def undo(ident: str) -> tuple[bool, str]:
    from .magie import to_trash

    info = _manifest(ident)
    if not info:
        return False, "Rien à annuler (la copie de sécurité n'existe plus)."
    if info.get("fait"):
        return False, "Cette action a déjà été annulée."
    folder = _root() / ident
    lines, ok = [], True
    for entry in info["chemins"]:
        path = Path(entry["chemin"])
        if path.exists() or path.is_symlink():
            moved, text = to_trash([path])
            if not moved:
                ok = False
                lines.append(f"✗ {path} : impossible de l'enlever ({text.splitlines()[0]})")
                continue
        if entry["existait"] and entry["copie"]:
            copy = folder / entry["copie"]
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                if copy.is_dir():
                    shutil.copytree(copy, path, symlinks=True)
                else:
                    shutil.copy2(copy, path)
                lines.append(f"↩️ remis comme avant : {path}")
            except OSError as exc:
                ok = False
                lines.append(f"✗ {path} : {exc}")
        else:
            lines.append(f"↩️ enlevé (n'existait pas avant) : {path}")
    info["fait"] = True
    (folder / "manifeste.json").write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding="utf-8")
    lines.append("La version d'après est dans la corbeille, au cas où." if ok else
                 "Une partie n'a pas pu être remise : regarde la corbeille.")
    return ok, "\n".join(lines)
