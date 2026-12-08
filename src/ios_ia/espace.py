"""« Mon espace » et « Connexions » : ce que l'utilisateur ajoute lui-même à ios-ia.

Mon espace : images, vidéos, musique et documents copiés (jamais déplacés)
dans le dossier de configuration d'ios-ia. L'IA ne lit pas leur contenu :
elle connaît seulement le nom et le genre de fichier, et peut proposer de
l'ouvrir — avec ta permission.

Connexions : des applications que tu branches toi-même au système (un
programme, avec un nom). L'IA peut seulement choisir une connexion par son nom ;
la commande vient toujours de ce que tu as enregistré, jamais de l'IA.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from .apparence import default_config_dir

KINDS = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".svg"},
    "vidéo": {".mp4", ".mkv", ".webm", ".mov", ".avi"},
    "musique": {".mp3", ".ogg", ".flac", ".wav", ".m4a", ".opus"},
    "document": {".pdf", ".txt", ".md", ".odt", ".docx", ".doc", ".xlsx", ".ods", ".csv", ".pptx", ".odp"},
}
# Jamais ouverts par l'IA : ces fichiers peuvent lancer un programme.
EXECUTABLE_SUFFIXES = {
    ".sh", ".bash", ".desktop", ".exe", ".bat", ".cmd", ".ps1", ".msi", ".appimage",
    ".py", ".pyw", ".jar", ".run", ".bin", ".vbs", ".js", ".lnk", ".scr", ".com",
}
MAX_FILE_BYTES = 4 * 1024**3


def espace_dir() -> Path:
    return default_config_dir() / "espace"


def kind_of(path: Path) -> str:
    suffix = path.suffix.lower()
    for kind, suffixes in KINDS.items():
        if suffix in suffixes:
            return kind
    return "fichier"


def list_espace(folder: Path | None = None) -> list[dict]:
    folder = folder or espace_dir()
    if not folder.is_dir():
        return []
    items = []
    for path in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and not path.is_symlink():
            items.append({"name": path.name, "kind": kind_of(path), "size": path.stat().st_size})
    return items


def add_to_espace(source: Path, folder: Path | None = None) -> Path:
    """Copie un fichier dans Mon espace (sans écraser) et renvoie la copie."""

    source = Path(source)
    if not source.is_file():
        raise ValueError(f"{source.name} n'est pas un fichier.")
    if source.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"{source.name} dépasse 4 Go.")
    folder = folder or espace_dir()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / source.name
    number = 2
    while target.exists():
        target = folder / f"{source.stem} ({number}){source.suffix}"
        number += 1
    shutil.copy2(source, target)
    return target


def espace_item(name: str, folder: Path | None = None) -> Path | None:
    """Fichier de Mon espace par son nom, sans jamais sortir du dossier."""

    if not isinstance(name, str) or not name or "/" in name or "\\" in name or name in {".", ".."}:
        return None
    folder = (folder or espace_dir()).resolve()
    candidate = (folder / name).resolve()
    if candidate.parent != folder or not candidate.is_file() or candidate.is_symlink():
        return None
    return candidate


def remove_from_espace(name: str, folder: Path | None = None) -> bool:
    item = espace_item(name, folder)
    if item is None:
        return False
    item.unlink()
    return True


def open_path(path: Path) -> str | None:
    """Ouvre un fichier avec l'application par défaut du système."""

    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
            return None
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if not opener:
            return "Aucun programme pour ouvrir ce fichier (xdg-open introuvable)."
        argv = [opener, "open", str(path)] if opener.endswith("gio") else [opener, str(path)]
        subprocess.Popen(argv, start_new_session=True, stdin=subprocess.DEVNULL,  # noqa: S603
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return None
    except OSError as exc:
        return f"Impossible d'ouvrir {path.name} : {exc}"


# --- Connexions --------------------------------------------------------------

_SLUG = re.compile(r"[^a-z0-9]+")


def connexions_dir() -> Path:
    return default_config_dir() / "connexions"


def slug(name: str) -> str:
    return _SLUG.sub("-", name.lower()).strip("-")[:40]


def list_connexions(folder: Path | None = None) -> list[dict]:
    folder = folder or connexions_dir()
    if not folder.is_dir():
        return []
    found = []
    for path in sorted(folder.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        command = data.get("commande")
        if (isinstance(data.get("nom"), str) and isinstance(command, list) and command
                and all(isinstance(part, str) for part in command)):
            found.append({"id": path.stem, "nom": data["nom"],
                          "description": str(data.get("description", ""))[:200], "commande": command})
    return found


def find_connexion(name: str, folder: Path | None = None) -> dict | None:
    if not isinstance(name, str):
        return None
    wanted = slug(name)
    for connexion in list_connexions(folder):
        if wanted in {connexion["id"], slug(connexion["nom"])}:
            return connexion
    return None


def add_connexion(nom: str, programme: str, description: str = "", folder: Path | None = None) -> dict:
    ident = slug(nom)
    if not ident:
        raise ValueError("Donne un nom à la connexion.")
    if not programme or not (Path(programme).is_file() or shutil.which(programme)):
        raise ValueError(f"Programme introuvable : {programme}")
    folder = folder or connexions_dir()
    folder.mkdir(parents=True, exist_ok=True)
    data = {"nom": nom.strip()[:60], "description": description.strip()[:200], "commande": [programme]}
    (folder / f"{ident}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"id": ident, **data}


def remove_connexion(ident: str, folder: Path | None = None) -> bool:
    path = (folder or connexions_dir()) / f"{slug(ident)}.json"
    if path.is_file():
        path.unlink()
        return True
    return False


def launch_connexion(connexion: dict) -> str | None:
    command = connexion["commande"]
    executable = command[0] if Path(command[0]).is_file() else shutil.which(command[0])
    if not executable:
        return f"Le programme de « {connexion['nom']} » est introuvable."
    try:
        if os.name == "nt" and Path(executable).suffix.lower() not in {".exe", ".com"}:
            os.startfile(executable)  # type: ignore[attr-defined]  # noqa: S606
        else:
            subprocess.Popen([executable, *command[1:]], start_new_session=True,  # noqa: S603
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    except OSError as exc:
        return f"Impossible de lancer « {connexion['nom']} » : {exc}"
    return None
