"""Personnalisation d'ios-ia : thèmes de couleur et fond d'écran.

Chaque personne peut mettre ios-ia à son image en parlant à l'IA
(« mets le thème vert », « change mon fond d'écran pour lac.png »).
L'IA propose seulement l'action ; le courtier valide le thème, le chemin
de l'image et demande une confirmation avant de toucher au bureau.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import unicodedata
from collections.abc import Callable
from pathlib import Path

RGB = tuple[int, int, int]

# accent, clair, sombre — l'orange reste la signature par défaut d'ios-ia.
THEMES: dict[str, dict[str, RGB]] = {
    "orange": {"accent": (255, 122, 0), "light": (255, 178, 91), "muted": (176, 104, 40)},
    "bleu-ciel": {"accent": (135, 206, 250), "light": (190, 230, 255), "muted": (90, 150, 190)},
    "vert": {"accent": (57, 255, 20), "light": (160, 255, 140), "muted": (60, 150, 60)},
    "violet": {"accent": (180, 90, 255), "light": (215, 170, 255), "muted": (120, 70, 170)},
    "rouge": {"accent": (255, 50, 50), "light": (255, 140, 140), "muted": (170, 50, 50)},
    "blanc": {"accent": (240, 240, 240), "light": (255, 255, 255), "muted": (150, 150, 150)},
}
DEFAULT_THEME = "orange"

THEME_ALIASES = {
    "bleu": "bleu-ciel",
    "bleu-pale": "bleu-ciel",
    "ciel": "bleu-ciel",
    "mauve": "violet",
    "rose": "violet",
    "blanche": "blanc",
    "verte": "vert",
    "rouges": "rouge",
}

WALLPAPER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# Fonds d'écran fournis avec ios-ia, repris de LexOS Pro (lexOS-2.0) d'Alex.
FONDS_DIR = Path(__file__).with_name("fonds")
BUILTIN_WALLPAPERS = {
    "lexos": "Le fond LexOS officiel, braise orange",
    "lexos-nomade": "LexOS Nomade, logo néon",
    "lexos-crt": "LexOS style écran cathodique",
    "lexos-pro": "La bannière LexOS Pro open source",
    "lexos-secu": "Le fond sécurité, rouge",
}


def builtin_wallpaper(name: str) -> Path | None:
    """Retourne l'image d'un fond intégré, ou None si le nom n'existe pas."""

    decomposed = unicodedata.normalize("NFKD", name.lower().strip())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    slug = "-".join(plain.replace("_", " ").split()).removesuffix(".jpg")
    slug = {"nomade": "lexos-nomade", "nomad": "lexos-nomade", "lexos-nomad": "lexos-nomade",
            "crt": "lexos-crt", "pro": "lexos-pro", "lexos-pro-open-source": "lexos-pro",
            "secu": "lexos-secu", "securite": "lexos-secu", "lexos-securite": "lexos-secu",
            "officiel": "lexos", "lexos-officiel": "lexos"}.get(slug, slug)
    if slug not in BUILTIN_WALLPAPERS:
        return None
    path = FONDS_DIR / f"{slug}.jpg"
    return path if path.is_file() else None


def normalize_theme(name: str) -> str | None:
    """Retourne le nom officiel d'un thème, ou None s'il n'existe pas."""

    decomposed = unicodedata.normalize("NFKD", name.lower().strip())
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    slug = "-".join(plain.replace("_", " ").split())
    slug = THEME_ALIASES.get(slug, slug)
    return slug if slug in THEMES else None


def default_config_dir() -> Path:
    override = os.getenv("IOS_IA_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    if os.name == "nt":
        base = Path(os.getenv("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.getenv("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "ios-ia"


def personal_wallpapers_dir() -> Path:
    """Dossier « Mes fonds » : les images que la personne ajoute elle-même."""

    return default_config_dir() / "fonds-perso"


def list_personal_wallpapers(folder: Path | None = None) -> list[Path]:
    folder = folder or personal_wallpapers_dir()
    try:
        return sorted(
            path for path in folder.iterdir()
            if path.is_file() and path.suffix.lower() in WALLPAPER_EXTENSIONS
        )
    except OSError:
        return []


def add_personal_wallpaper(source: Path, folder: Path | None = None) -> Path:
    """Copie une image choisie par la personne dans « Mes fonds » (jamais déplacée)."""

    source = Path(source)
    if source.suffix.lower() not in WALLPAPER_EXTENSIONS or not source.is_file():
        raise ValueError("Choisis une image : " + ", ".join(sorted(WALLPAPER_EXTENSIONS)))
    folder = folder or personal_wallpapers_dir()
    folder.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c.isalnum() or c in "-_ " else "-" for c in source.stem).strip() or "image"
    target = folder / f"{stem}{source.suffix.lower()}"
    number = 2
    while target.exists():
        target = folder / f"{stem} ({number}){source.suffix.lower()}"
        number += 1
    shutil.copyfile(source, target)
    return target


def personal_wallpaper(name: str, folder: Path | None = None) -> Path | None:
    """Retourne une image de « Mes fonds » par son nom de fichier, sans sortir du dossier."""

    folder = (folder or personal_wallpapers_dir()).resolve()
    candidate = (folder / name).resolve()
    try:
        candidate.relative_to(folder)
    except ValueError:
        return None
    if candidate.parent != folder or candidate.suffix.lower() not in WALLPAPER_EXTENSIONS:
        return None
    return candidate if candidate.is_file() else None


class AppearanceStore:
    """Préférences d'apparence enregistrées dans un petit fichier JSON."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path else default_config_dir() / "apparence.json"

    def load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def theme(self) -> str:
        return normalize_theme(str(self.load().get("theme", ""))) or DEFAULT_THEME

    def set_theme(self, theme: str) -> None:
        data = self.load()
        data["theme"] = theme
        self._save(data)

    def set_wallpaper(self, path: Path) -> None:
        data = self.load()
        data["wallpaper"] = str(path)
        self._save(data)

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )


class MemoryAppearanceStore(AppearanceStore):
    """Variante en mémoire pour les tests : rien n'est écrit sur le disque."""

    def __init__(self) -> None:
        self._data: dict = {}

    def load(self) -> dict:
        return dict(self._data)

    def _save(self, data: dict) -> None:
        self._data = dict(data)


def apply_wallpaper(image: Path) -> str | None:
    """Applique le fond d'écran. Retourne None si c'est réussi, sinon une erreur.

    Aucune commande shell : seulement des programmes connus avec des
    arguments fixes, et un chemin déjà validé par le courtier.
    """

    # Un fond intégré peut vivre dans un dossier temporaire (version .exe) :
    # on le copie d'abord dans le dossier de configuration pour qu'il reste.
    try:
        image.resolve().relative_to(FONDS_DIR.resolve())
    except ValueError:
        pass
    else:
        try:
            target_dir = default_config_dir() / "fonds"
            target_dir.mkdir(parents=True, exist_ok=True)
            target = target_dir / image.name
            shutil.copyfile(image, target)
            image = target
        except OSError as exc:
            return f"Impossible de copier le fond intégré : {exc}"

    if os.name == "nt":
        try:
            import ctypes

            spi_setdeskwallpaper, update_and_notify = 20, 0x01 | 0x02
            ok = ctypes.windll.user32.SystemParametersInfoW(
                spi_setdeskwallpaper, 0, str(image), update_and_notify
            )
        except (AttributeError, OSError) as exc:
            return f"Windows a refusé le changement : {exc}"
        return None if ok else "Windows a refusé le changement de fond d'écran."

    uri = image.resolve().as_uri()
    gsettings = shutil.which("gsettings")
    plasma = shutil.which("plasma-apply-wallpaperimage")
    lexos = shutil.which("lexos-fond-ecran")
    xfconf = shutil.which("xfconf-query")
    desktop = os.getenv("XDG_CURRENT_DESKTOP", "").upper()
    try:
        if lexos:
            # L'outil de LexOS Pro : tous les écrans et tous les espaces de travail.
            subprocess.run([lexos, str(image)], check=True, capture_output=True, timeout=30)
            return None
        if xfconf and ("XFCE" in desktop or not (plasma or gsettings)):
            return _apply_xfce(xfconf, image)
        if plasma:
            subprocess.run([plasma, str(image)], check=True, capture_output=True, timeout=15)
            return None
        if gsettings:
            for key in ("picture-uri", "picture-uri-dark"):
                subprocess.run(
                    [gsettings, "set", "org.gnome.desktop.background", key, uri],
                    check=True,
                    capture_output=True,
                    timeout=15,
                )
            return None
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Le bureau a refusé le changement : {exc}"
    return "Bureau non pris en charge pour l'instant (pris en charge : Windows, LexOS/XFCE, GNOME, KDE)."


def _apply_xfce(xfconf: str, image: Path) -> str | None:
    """XFCE garde une image par écran et par espace de travail : on les règle toutes."""

    listed = subprocess.run(
        [xfconf, "-c", "xfce4-desktop", "-l"], check=True, capture_output=True, text=True, timeout=15
    )
    properties = [line.strip() for line in listed.stdout.splitlines() if line.strip().endswith("/last-image")]
    if not properties:
        return "XFCE n'a encore aucun fond d'écran configuré : choisis-en un une fois dans ses réglages."
    for prop in properties:
        subprocess.run(
            [xfconf, "-c", "xfce4-desktop", "-p", prop, "-s", str(image)],
            check=True, capture_output=True, timeout=15,
        )
    return None


WallpaperApplier = Callable[[Path], "str | None"]
