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
import functools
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
    dirs = [home] + [Path(part) for part in system.split(":") if part]
    # Applications Flatpak et Snap (Logithèque d'Ubuntu) : elles ont leurs propres dossiers.
    for extra in (home / "flatpak" / "exports" / "share", Path("/var/lib/flatpak/exports/share"),
                  Path("/var/lib/snapd/desktop")):
        if extra not in dirs:
            dirs.append(extra)
    return dirs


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


def _start(argv: list[str]) -> subprocess.Popen:
    return subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, start_new_session=True)


def _failed(process: subprocess.Popen, wait: float = 1.5) -> str | None:
    """L'application a-t-elle planté tout de suite ? Retourne son message d'erreur."""
    try:
        code = process.wait(timeout=wait)
    except subprocess.TimeoutExpired:
        return None          # elle roule : c'est ouvert
    if code == 0:
        return None          # lanceur qui a passé la main (ex. gtk-launch, firefox déjà ouvert)
    error = (process.stderr.read() if process.stderr else b"").decode("utf-8", "replace").strip()
    return error.splitlines()[-1][:200] if error else f"code {code}"


def launch(app: App, wait: float = 1.5) -> str | None:
    """Ouvre l'application. Retourne None si c'est réussi, sinon un message clair.

    On lance d'abord la ligne Exec du .desktop (fiable dans WSL), puis gtk-launch en secours,
    et on vérifie qu'elle ne plante pas dans la première seconde et demie.
    """

    if os.name == "nt":
        try:
            os.startfile(app.command)  # type: ignore[attr-defined]
            return None
        except OSError as exc:
            return f"Impossible de lancer {app.name} : {exc}"
    attempts = []
    argv = _exec_argv(app.command)
    if argv and (shutil.which(argv[0]) or Path(argv[0]).is_file()):
        attempts.append(argv)
    gtk_launch = shutil.which("gtk-launch")
    if gtk_launch:
        attempts.append([gtk_launch, app.ident])
    if not attempts:
        return f"Impossible de lancer {app.name} : le programme « {argv[0] if argv else app.command} » est introuvable."
    last = ""
    for attempt in attempts:
        try:
            error = _failed(_start(attempt), wait)
        except OSError as exc:
            error = str(exc)
        if error is None:
            return None
        last = error
    return f"{app.name} ne s'est pas ouvert : {last}"


ICON_THEMES = ("Papirus", "Papirus-Dark", "Yaru", "elementary-xfce", "elementary-xfce-dark", "Adwaita",
               "breeze", "Humanity", "hicolor")
ICON_SIZES = ("256x256", "128x128", "96x96", "64x64", "48x48", "512x512", "32x32")


def current_icon_theme() -> str | None:
    """Le thème d'icônes choisi dans le bureau (XFCE ou GNOME), s'il est connu."""

    if shutil.which("xfconf-query"):
        name = _run(["xfconf-query", "-c", "xsettings", "-p", "/Net/IconThemeName"]).strip()
        if name:
            return name
    if shutil.which("gsettings"):
        name = _run(["gsettings", "get", "org.gnome.desktop.interface", "icon-theme"]).strip().strip("'")
        if name:
            return name
    return None


def _svg_to_png(svg: Path, size: int) -> Path | None:
    """Les icônes officielles sont souvent en SVG : on en garde une copie PNG en cache."""

    cache = Path(os.getenv("XDG_CACHE_HOME") or Path.home() / ".cache") / "ios-ia" / "icones"
    import hashlib

    digest = hashlib.sha1(str(svg).encode("utf-8")).hexdigest()[:10]
    target = cache / f"{svg.stem}-{digest}-{size}.png"
    try:
        if target.is_file() and target.stat().st_mtime >= svg.stat().st_mtime:
            return target
        cache.mkdir(parents=True, exist_ok=True)
        converter = shutil.which("rsvg-convert")
        if converter:
            subprocess.run([converter, "-w", str(size), "-h", str(size), "-o", str(target), str(svg)],
                           check=True, capture_output=True, timeout=10)
            return target if target.is_file() else None
        try:
            import cairosvg  # type: ignore[import-not-found]
        except ImportError:
            return None
        cairosvg.svg2png(url=str(svg), write_to=str(target), output_width=size, output_height=size)
        return target if target.is_file() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _usable(path: Path, size: int) -> Path | None:
    suffix = path.suffix.lower()
    if suffix in {".png", ".xpm", ".jpg", ".jpeg", ".webp", ".ico", ".bmp"}:
        return path
    if suffix in {".svg", ".svgz"}:
        return _svg_to_png(path, size)
    return None


def _size_of(folder: str) -> int:
    if folder == "scalable":
        return 10_000
    digits = folder.split("x")[0].split("@")[0]
    return int(digits) if digits.isdigit() else 0


def _best_in_theme(root: Path, icon: str, size: int) -> Path | None:
    """Toutes les dispositions de thèmes : 48x48/apps (hicolor, Papirus), apps/48 (Humanity),
    scalable/apps (Adwaita). On prend la plus grande taille utile."""
    found = []
    for pattern in (f"*/apps/{icon}.*", f"apps/*/{icon}.*", f"*/applications/{icon}.*"):
        for candidate in root.glob(pattern):
            folder = candidate.parent.name if candidate.parent.name not in {"apps", "applications"} \
                else candidate.parent.parent.name
            found.append((_size_of(folder), candidate))
    for _, candidate in sorted(found, key=lambda item: -item[0]):
        usable = _usable(candidate, size)
        if usable:
            return usable
    return None


@functools.lru_cache(maxsize=512)
def icon_path(icon: str, size: int = 128) -> Path | None:
    """Trouve l'icône officielle d'une application : son thème, puis les thèmes courants
    (PNG ou SVG converti), puis pixmaps. Toujours un fichier image que Pillow sait lire."""

    if not icon:
        return None
    direct = Path(icon)
    if direct.is_absolute():
        return _usable(direct, size) if direct.is_file() else None
    themes = list(ICON_THEMES)
    chosen = current_icon_theme()
    if chosen:
        themes.insert(0, chosen)
    bases = _data_dirs() + [Path.home() / ".icons"]
    for theme in themes:
        for base in bases:
            root = base / "icons" / theme if base.name != ".icons" else base / theme
            if not root.is_dir():
                continue
            found = _best_in_theme(root, icon, size)
            if found:
                return found
    for base in bases:
        for suffix in (".png", ".svg", ".xpm"):
            candidate = base / "pixmaps" / f"{icon}{suffix}"
            if candidate.is_file():
                found = _usable(candidate, size)
                if found:
                    return found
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


def claude_desktop() -> Path | None:
    """L'application Claude de bureau, si elle est installée (Windows, macOS, Linux)."""

    candidates = []
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        candidates += [local / "AnthropicClaude" / "claude.exe", local / "Programs" / "Claude" / "Claude.exe"]
    else:
        for name in ("claude-desktop", "Claude"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))
        candidates.append(Path("/Applications/Claude.app/Contents/MacOS/Claude"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def open_terminal_with(argv: list[str]) -> str | None:
    """Ouvre un terminal qui lance argv (une liste FIXE, jamais du texte de l'IA)."""

    if os.name == "nt":
        try:
            subprocess.Popen(["cmd", "/c", "start", "Claude Code", "cmd", "/k", *argv])
            return None
        except OSError as exc:
            return f"Impossible d'ouvrir le terminal : {exc}"
    program = shutil.which(argv[0]) or str(Path.home() / ".local" / "bin" / argv[0])
    for name, flag in TERMINALS:
        path = shutil.which(name)
        if path:
            try:
                subprocess.Popen([path, flag, program, *argv[1:]], start_new_session=True,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return None
            except OSError:
                continue
    return "Aucun terminal trouvé sur ce système."
