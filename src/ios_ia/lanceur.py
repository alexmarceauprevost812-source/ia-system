"""Lanceur d'applications du dock ios-ia.

Le dock est un raccourci cliqué par la personne elle-même : il ne passe pas par
l'IA ni par le courtier d'actions (comme le dock de n'importe quel bureau).
L'IA, elle, ne peut toujours ouvrir que les applications de la liste du service.

Sous Linux, les applications viennent des fichiers .desktop installés
(LexOS, XFCE, GNOME, KDE). Sous Windows, d'une petite liste d'applications
de base.
"""

from __future__ import annotations

import configparser
import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class App:
    ident: str          # identifiant stable : nom du fichier .desktop, ou nom Windows
    name: str           # nom affiché
    command: str        # ligne Exec (Linux) ou nom à ouvrir (Windows)
    icon: str = ""      # nom d'icône ou chemin


WINDOWS_APPS = (
    App("explorer", "Fichiers", "explorer"),
    App("msedge", "Edge", "msedge"),
    App("notepad", "Bloc-notes", "notepad"),
    App("ms-settings:", "Paramètres", "ms-settings:"),
    App("cmd", "Terminal", "cmd"),
)

# Applications épinglées par défaut, si elles existent sur le système.
DEFAULT_PINS_LINUX = (
    ("lexos-pro-terminal", "xfce4-terminal", "org.gnome.Terminal", "org.kde.konsole"),
    ("thunar", "org.gnome.Nautilus", "org.kde.dolphin", "pcmanfm"),
    ("firefox-esr", "firefox", "lexnav", "chromium"),
    ("lexos-settings", "xfce-settings-manager", "org.gnome.Settings", "systemsettings"),
)


def _data_dirs() -> list[Path]:
    home = Path(os.getenv("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    system = os.getenv("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    return [home] + [Path(part) for part in system.split(":") if part]


def _read_desktop(path: Path) -> App | None:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
        entry = parser["Desktop Entry"]
    except (configparser.Error, KeyError, OSError, UnicodeDecodeError):
        return None
    if entry.get("Type", "Application") != "Application":
        return None
    if entry.get("NoDisplay", "false").lower() == "true" or entry.get("Hidden", "false").lower() == "true":
        return None
    command = entry.get("Exec", "").strip()
    if not command:
        return None
    name = entry.get("Name[fr]") or entry.get("Name") or path.stem
    return App(path.stem, name.strip(), command, entry.get("Icon", "").strip())


def list_apps() -> list[App]:
    """Toutes les applications installées, triées par nom."""

    if os.name == "nt":
        return list(WINDOWS_APPS)
    found: dict[str, App] = {}
    for base in _data_dirs():
        folder = base / "applications"
        try:
            files = sorted(folder.glob("*.desktop"))
        except OSError:
            continue
        for path in files:
            if path.stem in found:
                continue  # le dossier personnel a priorité
            app = _read_desktop(path)
            if app:
                found[path.stem] = app
    return sorted(found.values(), key=lambda app: app.name.lower())


def find_app(ident: str, apps: list[App] | None = None) -> App | None:
    for app in apps if apps is not None else list_apps():
        if app.ident == ident:
            return app
    return None


def default_pins(apps: list[App] | None = None) -> list[str]:
    apps = apps if apps is not None else list_apps()
    if os.name == "nt":
        return [app.ident for app in WINDOWS_APPS[:4]]
    known = {app.ident for app in apps}
    pins = []
    for choices in DEFAULT_PINS_LINUX:
        for ident in choices:
            if ident in known:
                pins.append(ident)
                break
    return pins


def _exec_argv(command: str) -> list[str]:
    """Ligne Exec d'un .desktop → arguments, sans les codes %f, %U, etc."""

    try:
        parts = shlex.split(command)
    except ValueError:
        return []
    return [part for part in parts if not (len(part) == 2 and part.startswith("%"))]


def launch(app: App) -> str | None:
    """Ouvre l'application. Retourne None si c'est réussi, sinon un message."""

    try:
        if os.name == "nt":
            os.startfile(app.command)  # type: ignore[attr-defined]
            return None
        gtk_launch = shutil.which("gtk-launch")
        if gtk_launch:
            argv = [gtk_launch, app.ident]
        else:
            argv = _exec_argv(app.command)
            if not argv or not shutil.which(argv[0]):
                return f"Impossible de lancer {app.name}."
        subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        return None
    except OSError as exc:
        return f"Impossible de lancer {app.name} : {exc}"


def icon_path(icon: str, size: int = 48) -> Path | None:
    """Trouve le fichier PNG d'une icône (thème hicolor, pixmaps, chemin direct)."""

    if not icon:
        return None
    direct = Path(icon)
    if direct.is_absolute():
        return direct if direct.is_file() and direct.suffix.lower() == ".png" else None
    candidates = []
    for base in _data_dirs():
        for theme in ("hicolor", "Papirus", "Adwaita", "elementary-xfce"):
            for folder in (f"{size}x{size}", "64x64", "128x128", "256x256", "32x32", "512x512"):
                candidates.append(base / "icons" / theme / folder / "apps" / f"{icon}.png")
        candidates.append(base / "pixmaps" / f"{icon}.png")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


TERMINALS = (("xfce4-terminal", "-x"), ("x-terminal-emulator", "-e"), ("gnome-terminal", "--"),
             ("konsole", "-e"), ("xterm", "-e"))


def open_ios_ia_terminal() -> str | None:
    """Ouvre le terminal (celui de LexOS Pro s'il est là) avec ios-ia dedans."""

    if os.name == "nt":
        try:
            subprocess.Popen(["cmd", "/c", "start", "ios-ia", "cmd", "/k", "ios-ia"])
            return None
        except OSError as exc:
            return f"Impossible d'ouvrir le terminal : {exc}"
    program = shutil.which("ios-ia") or "ios-ia"
    for name, flag in TERMINALS:
        path = shutil.which(name)
        if path:
            try:
                subprocess.Popen([path, flag, program], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return None
            except OSError:
                continue
    return "Aucun terminal trouvé sur ce système."
