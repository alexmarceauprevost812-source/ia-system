"""Intégration d'ios-ia au bureau Linux (LexOS, XFCE, GNOME, KDE).

``ios-ia --installer-bureau`` ajoute ios-ia au menu des applications (donc
au dock), avec son icône. ``--demarrage-auto`` le lance aussi à l'ouverture
de la session. Tout est écrit dans le dossier personnel : aucun droit
d'administrateur, et ``--desinstaller-bureau`` retire tout.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

ICONES = Path(__file__).with_name("icones")
NOM = "ios-ia.desktop"
NOM_ILOT = "ios-ia-ilot.desktop"


def _data_home() -> Path:
    return Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")


def _config_home() -> Path:
    return Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config")


def desktop_entry(python: str | None = None) -> str:
    python = python or sys.executable
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ios-ia\n"
        "GenericName=Assistant système IA\n"
        "Comment=Parle à ton système : Claude, IA locale et règles hors ligne\n"
        f"Exec={python} -m ios_ia.gui --provider hybride\n"
        "Icon=ios-ia\n"
        "Terminal=false\n"
        "Categories=System;Utility;\n"
        "Keywords=IA;assistant;système;Claude;Ollama;\n"
        "StartupWMClass=ios-ia\n"
    )


def ilot_entry(python: str | None = None) -> str:
    """La pastille ios-ia en haut au centre, lancée à l'ouverture de la session."""
    python = python or sys.executable
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=ios-ia (îlot)\n"
        "Comment=La pastille ios-ia en haut de l'écran, sur tous les bureaux\n"
        f"Exec={python} -m ios_ia.gui --provider hybride --ilot\n"
        "Icon=ios-ia\n"
        "Terminal=false\n"
        "NoDisplay=true\n"
        "X-GNOME-Autostart-Delay=4\n"
    )


def install_ilot() -> Path:
    auto = _config_home() / "autostart" / NOM_ILOT
    auto.parent.mkdir(parents=True, exist_ok=True)
    auto.write_text(ilot_entry(), encoding="utf-8")
    return auto


def install(autostart: bool = False) -> list[Path]:
    written: list[Path] = []
    for size, source in (("256x256", "ios-ia-256.png"), ("512x512", "ios-ia.png")):
        target = _data_home() / "icons" / "hicolor" / size / "apps" / "ios-ia.png"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ICONES / source, target)
        written.append(target)
    entry = desktop_entry()
    menu = _data_home() / "applications" / NOM
    menu.parent.mkdir(parents=True, exist_ok=True)
    menu.write_text(entry, encoding="utf-8")
    menu.chmod(0o755)
    written.append(menu)
    auto = _config_home() / "autostart" / NOM
    if autostart:
        auto.parent.mkdir(parents=True, exist_ok=True)
        auto.write_text(entry, encoding="utf-8")
        written.append(auto)
    return written


def uninstall() -> list[Path]:
    removed = []
    for path in (
        _data_home() / "applications" / NOM,
        _config_home() / "autostart" / NOM,
        _config_home() / "autostart" / NOM_ILOT,
        _data_home() / "icons" / "hicolor" / "256x256" / "apps" / "ios-ia.png",
        _data_home() / "icons" / "hicolor" / "512x512" / "apps" / "ios-ia.png",
    ):
        if path.exists():
            path.unlink()
            removed.append(path)
    return removed
