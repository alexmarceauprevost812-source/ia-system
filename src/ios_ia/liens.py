"""Chemins cliquables : un fichier ou un dossier dans une réponse s'ouvre d'un clic, comme un lien web.

Sécurité : un clic ne LANCE jamais un programme. Pour un .exe, .bat, .ps1, .sh… ios-ia ouvre
seulement le dossier qui le contient (le fichier y est sélectionné sous Windows).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

MAX_LINKS = 4

# Ce qu'un double-clic pourrait exécuter : jamais ouvert directement.
RUNNABLE = {".exe", ".bat", ".cmd", ".com", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh",
            ".msi", ".msp", ".scr", ".hta", ".cpl", ".jar", ".lnk", ".url", ".reg", ".sh", ".bash", ".zsh",
            ".py", ".pyw", ".pl", ".rb", ".appimage", ".desktop", ".run", ".bin", ".deb", ".rpm", ".apk"}

_WINDOWS = re.compile(r"[A-Za-z]:\\[^\n\r\"<>|*?]*")
_UNIX = re.compile(r"(?<![\w:/.])(?:~|/(?:home|mnt|media|tmp|root|Users|opt|srv)\b)[^\n\r\"<>|*?]*")
_TRAIL = ".,;:!?)»”’'` "


def _shrink(candidate: str) -> Path | None:
    """Le texte après un chemin peut contenir des mots : on raccourcit jusqu'à un chemin qui existe."""
    text = candidate.rstrip(_TRAIL)
    for _ in range(12):
        if not text:
            return None
        path = Path(os.path.expanduser(text))
        try:
            if path.exists():
                return path
        except OSError:
            return None
        cut = max(text.rfind(" "), text.rfind("\t"))
        if cut <= 2:
            return None
        text = text[:cut].rstrip(_TRAIL)
    return None


def find_paths(text: str) -> list[Path]:
    """Les fichiers et dossiers QUI EXISTENT, cités dans un texte (au plus 4)."""
    if not isinstance(text, str) or not text:
        return []
    found: list[Path] = []
    for pattern in (_WINDOWS, _UNIX):
        for match in pattern.finditer(text):
            path = _shrink(match.group(0))
            if path is None:
                continue
            if any(_same(path, other) for other in found):
                continue
            found.append(path)
            if len(found) >= MAX_LINKS:
                return found
    return found


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return str(a) == str(b)


def is_runnable(path: Path) -> bool:
    if path.suffix.lower() in RUNNABLE:
        return True
    return os.name != "nt" and path.is_file() and os.access(path, os.X_OK) and not path.suffix


def label(path: Path) -> str:
    kind = "📂" if path.is_dir() else ("📁" if is_runnable(path) else "📄")
    return f"{kind} {path.name or str(path)}"


def open_link(path: Path, *, opener=None) -> str | None:
    """Ouvre le lien. Retourne None si c'est réussi, sinon un message."""
    if not path.exists():
        return f"Introuvable : {path}"
    run = opener or _open
    if path.is_dir():
        return run(path, None)
    if is_runnable(path):
        return run(path.parent, path)       # on montre le programme, on ne le lance pas
    return run(path, None)


def _open(target: Path, select: Path | None) -> str | None:
    try:
        if os.name == "nt":
            if select is not None:
                subprocess.Popen(["explorer", f"/select,{select}"])  # noqa: S603,S607
            else:
                os.startfile(str(target))  # type: ignore[attr-defined]  # noqa: S606
            return None
        tool = shutil.which("xdg-open") or shutil.which("gio") or shutil.which("open")
        if not tool:
            return "Aucun programme pour ouvrir ça (xdg-open introuvable)."
        argv = [tool, "open", str(target)] if tool.endswith("gio") else [tool, str(target)]
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,  # noqa: S603
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return None
    except OSError as exc:
        return f"Impossible d'ouvrir {target.name} : {exc}"
