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
import re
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


# --- Applications ouvertes (les ronds d'OnionNav à gauche du bureau) ----------

SKIP_CLASSES = {"ios-ia", "xfdesktop", "xfce4-panel", "plank", "conky", "desktop_window", "lexosdock",
                "tk", "wrapper-2.0", "xfce4-notifyd"}


def _run(argv: list[str]) -> str:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=2).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def open_windows() -> list[dict]:
    """Fenêtres ouvertes : [{id, title, cls}]. Linux X11 (wmctrl ou xprop) ou Windows."""

    if os.name == "nt":
        return _windows_open_windows()
    found = []
    if shutil.which("wmctrl"):
        for line in _run(["wmctrl", "-lx"]).splitlines():
            parts = line.split(None, 4)
            if len(parts) >= 4 and parts[1] != "-1":
                cls = parts[2].split(".")[-1]
                found.append({"id": parts[0], "title": parts[4] if len(parts) > 4 else cls, "cls": cls})
    elif shutil.which("xprop"):
        listing = _run(["xprop", "-root", "_NET_CLIENT_LIST"])
        for window in re.findall(r"0x[0-9a-fA-F]+", listing.partition("#")[2]):
            props = _run(["xprop", "-id", window, "WM_CLASS", "_NET_WM_NAME", "_NET_WM_WINDOW_TYPE"])
            if "_NET_WM_WINDOW_TYPE_NORMAL" not in props and "_NET_WM_WINDOW_TYPE" in props:
                continue
            classes = re.findall(r'"([^"]*)"', props.split("WM_CLASS", 1)[-1].split("\n", 1)[0])
            title = re.search(r'_NET_WM_NAME\(UTF8_STRING\) = "(.*)"', props)
            cls = classes[-1] if classes else "?"
            found.append({"id": window, "title": title.group(1) if title else cls, "cls": cls})
    return [w for w in found if w["cls"].lower() not in SKIP_CLASSES]


def activate_window(window_id) -> str | None:
    if os.name == "nt":
        try:
            import ctypes

            user32 = ctypes.windll.user32  # type: ignore[attr-defined]
            user32.ShowWindow(int(window_id), 9)  # SW_RESTORE
            user32.SetForegroundWindow(int(window_id))
            return None
        except (OSError, ValueError, AttributeError) as exc:
            return f"Impossible d'afficher la fenêtre : {exc}"
    for argv in (["wmctrl", "-ia", str(window_id)], ["xdotool", "windowactivate", str(window_id)]):
        if shutil.which(argv[0]):
            try:
                subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return None
            except OSError:
                continue
    return "Installe wmctrl pour passer d'une application à l'autre (sudo apt install wmctrl)."


def _windows_open_windows() -> list[dict]:
    try:
        import ctypes
        from ctypes import wintypes
    except ImportError:
        return []
    user32 = ctypes.windll.user32  # type: ignore[attr-defined]
    found: list[dict] = []
    skip_titles = {"Program Manager", "Paramètres", "Settings", "Microsoft Text Input Application"}

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _):
        if user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):  # GW_OWNER
            length = user32.GetWindowTextLengthW(hwnd)
            if length:
                buffer = ctypes.create_unicode_buffer(length + 1)
                user32.GetWindowTextW(hwnd, buffer, length + 1)
                title = buffer.value
                if title and title not in skip_titles and "ios-ia" not in title.lower():
                    found.append({"id": int(hwnd), "title": title, "cls": title.split(" - ")[-1]})
        return True

    user32.EnumWindows(callback, 0)
    return found[:30]


def app_for_window(window: dict, apps: list | None = None):
    """Retrouve l'application installée d'une fenêtre (pour son icône)."""

    cls = window.get("cls", "").lower()
    for app in apps if apps is not None else list_apps():
        if app.ident.lower() == cls or app.name.lower() == cls or app.ident.lower().startswith(cls):
            return app
    return None


STORE_IDS = ("lexos-logitheque", "org.gnome.Software", "gnome-software", "snap-store_snap-store",
             "snap-store", "io.github.flattool.Warehouse", "org.kde.discover", "mintinstall")


def store_app(apps: list | None = None):
    """La logithèque installée (LexOS, Ubuntu, GNOME, KDE…) pour télécharger des applications."""

    apps = apps if apps is not None else list_apps()
    for ident in STORE_IDS:
        app = find_app(ident, apps)
        if app:
            return app
    if os.name == "nt":
        return App("ms-windows-store:", "Microsoft Store", "ms-windows-store:", "")
    return None
