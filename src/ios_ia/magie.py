"""Le mode magique : Claude propose une vraie commande, TOI tu valides, ios-ia l'exécute.

Règles :
* seulement quand le cerveau est CLAUDE — l'IA locale (Ollama, modèles modifiés)
  garde les pouvoirs connus et ne peut jamais proposer de commande ;
* désactivé par défaut : on l'active dans les Réglages (ou ios-ia --mode-magique oui) ;
* CHAQUE commande est montrée et demande ta permission, même si le fichier de
  permissions dit « allow » ;
* chaque commande est classée et signée : 🟢 lecture / 🟠 modifie → taper « oui » ;
  🔴 dangereuse (effacer un fichier précis, redémarrer…) → taper « OUI » en majuscules ;
  ⛔ interdite (sudo, disques, code caché ou téléchargé, secrets, effacer en masse) → jamais ;
* durée limitée (2 min), sortie limitée, rien n'est lu au clavier, tout est journalisé.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

TIMEOUT_S = 120
MAX_OUTPUT = 6000
MAX_COMMAND = 600
MAX_STEPS = 6
MAX_PER_MINUTE = 10

GREEN, ORANGE, RED, FORBIDDEN = "vert", "orange", "rouge", "interdit"
LABELS = {GREEN: "🟢 lecture seulement", ORANGE: "🟠 modifie quelque chose", RED: "🔴 dangereuse",
          FORBIDDEN: "⛔ interdite"}

# Programmes qui ne font que lire ou montrer (s'ils ne sont pas détournés plus bas).
READ_ONLY = {
    "ls", "dir", "cat", "head", "tail", "less", "more", "wc", "grep", "egrep", "rg", "find", "locate", "which",
    "whereis", "type", "file", "stat", "du", "df", "free", "uptime", "uname", "hostname", "whoami", "id", "date",
    "cal", "ps", "pgrep", "top", "htop", "lsblk", "lscpu", "lsusb", "lspci", "lsmod", "ip", "ifconfig", "iwconfig",
    "nmcli", "ping", "dig", "nslookup", "host", "curl", "wget", "echo", "printf", "pwd", "env", "printenv",
    "nvidia-smi", "sensors", "journalctl", "dmesg", "systemctl", "apt", "apt-cache", "dpkg", "flatpak", "snap",
    "pip", "python3", "git", "tree", "sort", "uniq", "cut", "awk", "sed", "jq", "xrandr", "wmctrl", "xdotool",
    "neofetch", "fastfetch", "lsb_release", "md5sum", "sha256sum",
    # Windows (PowerShell)
    "get-childitem", "get-content", "get-process", "get-service", "get-computerinfo", "get-volume", "get-disk",
    "get-netadapter", "get-netipaddress", "test-connection", "get-date", "get-item", "select-string",
    "measure-object", "get-psdrive", "get-ciminstance", "get-wmiobject", "ipconfig", "systeminfo", "tasklist",
    "where.exe", "where", "hostname.exe", "format-table", "format-list", "select-object", "sort-object",
    "where-object", "group-object", "foreach-object", "write-output", "write-host", "out-string", "get-itemproperty",
    "get-childitem", "get-location", "get-command", "get-help", "get-hotfix", "get-physicaldisk", "get-counter",
    "get-netconnectionprofile", "get-winevent", "get-eventlog", "test-path", "resolve-path", "split-path",
    "join-path", "convertto-json", "convertfrom-json", "convertto-csv", "get-filehash", "get-uptime",
    "get-timezone", "get-culture", "get-host", "get-appxpackage", "get-package",
}
# Sous-commandes qui MODIFIENT, même pour un programme surtout « lecture ».
WRITING_SUBCOMMANDS = {
    "systemctl": {"start", "stop", "restart", "enable", "disable", "mask", "kill", "reload"},
    "apt": {"install", "remove", "purge", "upgrade", "full-upgrade", "autoremove", "update"},
    "dpkg": {"-i", "--install", "-r", "--remove", "-P", "--purge"},
    "flatpak": {"install", "uninstall", "update", "remove"},
    "snap": {"install", "remove", "refresh"},
    "pip": {"install", "uninstall"},
    "git": {"push", "commit", "reset", "checkout", "clean", "rebase", "merge", "pull", "rm", "mv", "stash"},
    "nmcli": {"connection", "con", "c", "radio", "device", "dev", "d", "general", "networking"},
    "ip": {"link", "addr", "route"},
    "xrandr": {"--output", "--auto", "--off", "--mode", "--brightness"},
}

# INTERDIT, même avec « OUI » : ce qui peut détruire l'ordi, cacher ce qu'on fait,
# prendre les droits d'administrateur en douce ou voler des secrets.
FORBIDDEN_PATTERNS = [
    (r"\b(sudo|su|pkexec|doas|runas)\b", "demande les droits d'administrateur"),
    (r"\bmkfs|\bfdisk\b|\bparted\b|\bdd\b|\bformat(-volume)?\b|\bdiskpart\b|clear-disk", "touche aux disques"),
    (r"\b(curl|wget|iwr|invoke-webrequest|irm|invoke-restmethod)\b[^|]*\|\s*(sh|bash|zsh|iex|python)",
     "exécute du code téléchargé"),
    (r"\b(iex|invoke-expression)\b|\beval\b|base64\s+-d|frombase64string", "exécute du code caché"),
    (r">\s*/dev/(sd|nvme|hd)|>\s*/etc/|>\s*/boot/|/etc/(passwd|shadow|sudoers)", "écrit dans le système"),
    (r":\(\)\s*\{|\bfork\s*bomb", "bloquerait l'ordinateur"),
    (r"~/\.ssh|\.ssh/|id_rsa|\.gnupg|/\.aws/|\.env\b|credentials|password|passwd|token", "touche à des secrets"),
    (r"\b(mv|move|move-item|ren|rename-item)\b[^;|&]*\s(/|~/?$|c:\\\\?\s*$)", "déplace vers la racine du système"),
    (r"\bfind\b[^;|&]*\s-(delete|exec|execdir|ok)\b", "efface ou exécute en masse"),
    (r"\b(shred|wipe)\b", "détruit des fichiers pour toujours"),
    (r"\b(chmod|chown|chgrp)\b[^;|&]*\s(/|~/?|\$home)\s*$|\b(icacls|takeown)\b[^;|&]*c:\\\\?\s",
     "change les droits de tout le système"),
]
# ROUGE : permis seulement avec la signature forte « OUI » en majuscules (étape 2).
RED_PATTERNS = [
    (r"\brm\b|\brmdir\b|\bunlink\b|remove-item|\bdel\b|\berase\b|\brd\b", "efface des fichiers"),
    (r"\b(shutdown|reboot|poweroff|halt|init\s+[06]|restart-computer|stop-computer)\b", "arrête ou redémarre"),
    (r"\b(chmod|chown|chgrp)\b[^;|&]*\s-\w*[rR]|\b(icacls|takeown)\b", "change les droits de beaucoup de fichiers"),
    (r"\bcrontab\b|\bat\s+(now|\d)|set-executionpolicy|reg(\.exe)?\s+(add|delete)|new-itemproperty|set-itemproperty",
     "change le démarrage ou le registre"),
    (r"\b(kill|killall|pkill|stop-process|taskkill)\b", "ferme des programmes"),
]

# Effacer : seulement des cibles PRÉCISES (pas tout le dossier perso, la racine, ni d'étoile).
_BROAD_DELETE = re.compile(
    r"(\brm\b|\brmdir\b|remove-item|\bdel\b|\berase\b|\brd\b)[^;|&]*"
    r"(\*|\$|`|\s(/|~|~/|\.|\./|\.\.|\.\./?|\$home|c:\\\\?|/home(/[^/\s]+)?/?|/[a-z]+/?)(\s|$)|--no-preserve-root)"
)


# Dossiers connus : écrits EN TOUTES LETTRES avant le classement, pour que la personne
# signe le vrai chemin (et qu'une variable vide ne puisse jamais devenir « / »).
_CSIDL = {"mydocuments": 5, "personal": 5, "desktop": 0, "desktopdirectory": 16, "mymusic": 13,
          "myvideos": 14, "mypictures": 39, "userprofile": 40}


_XDG = {5: "DOCUMENTS", 0: "DESKTOP", 16: "DESKTOP", 13: "MUSIC", 14: "VIDEOS", 39: "PICTURES", -1: "DOWNLOAD"}


def _xdg_folder(kind: str) -> str | None:
    """Linux : le vrai dossier selon ~/.config/user-dirs.dirs (« Téléchargements » sur un Linux en français)."""
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
    try:
        for line in config.read_text(encoding="utf-8").splitlines():
            match = re.match(rf'\s*XDG_{kind}_DIR="(.+)"', line)
            if match:
                value = match.group(1).replace("$HOME", str(Path.home()))
                if value.rstrip("/") != str(Path.home()):
                    return value
    except OSError:
        pass
    return None


def known_folder(name: str) -> str | None:
    key = name.strip().strip("'\"").lower()
    home = Path.home()
    if key in {"downloads", "telechargements"}:
        if os.name != "nt":
            found = _xdg_folder("DOWNLOAD")
            if found:
                return found
        return str(home / "Downloads")
    if os.name != "nt" and key in _CSIDL and _CSIDL[key] in _XDG:
        found = _xdg_folder(_XDG[_CSIDL[key]])
        if found:
            return found
    if key not in _CSIDL:
        return None
    if os.name == "nt":
        try:
            import ctypes

            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(0, _CSIDL[key], 0, 0, buf) == 0 and buf.value:
                return buf.value
        except (OSError, AttributeError):
            pass
    fallback = {5: "Documents", 0: "Desktop", 16: "Desktop", 13: "Music", 14: "Videos", 39: "Pictures", 40: ""}
    return str(home / fallback[_CSIDL[key]]) if fallback[_CSIDL[key]] else str(home)


def expand_known_paths(command: str) -> str:
    """Remplace $HOME, $env:USERPROFILE, ${HOME} et GetFolderPath('MyDocuments') par le vrai chemin."""
    home = str(Path.home())

    def folder(match: re.Match) -> str:
        return known_folder(match.group(1)) or match.group(0)

    text = re.sub(r"\$\(\s*\[(?:System\.)?Environment\]::GetFolderPath\(\s*['\"]?(\w+)['\"]?\s*\)\s*\)",
                  folder, command, flags=re.I)
    def quoted_folder(match: re.Match) -> str:
        path = known_folder(match.group(1))
        return f'"{path}"' if path else match.group(0)

    text = re.sub(r"\[(?:System\.)?Environment\]::GetFolderPath\(\s*['\"]?(\w+)['\"]?\s*\)", quoted_folder, text,
                  flags=re.I)
    text = re.sub(r"\(\s*(\"[^\"$`()]*\")\s*\)", r"\1", text)   # ("C:\…") → "C:\…"
    text = re.sub(r"\$env:(?:USERPROFILE|HOME)\b|\$\{HOME\}|\$HOME\b", lambda _m: home, text, flags=re.I)
    # (Join-Path "C:\…\Documents" 'Test') → "C:\…\Documents\Test" quand les deux morceaux sont écrits.
    piece = r"(\"[^\"$`()]+\"|'[^'$`()]+'|[^\s\"'$`()]+)"
    join = re.compile(rf"\(\s*Join-Path\s+(?:-Path\s+)?{piece}\s+(?:-ChildPath\s+)?{piece}\s*\)", re.I)

    def joined(match: re.Match) -> str:
        left, right = (p.strip("'\"") for p in match.groups())
        sep = "\\" if ("\\" in left or re.match(r"[a-z]:", left, re.I)) else "/"
        return '"' + left.rstrip("\\/") + sep + right.lstrip("\\/") + '"'

    for _ in range(3):
        text = join.sub(joined, text)
    return text


_DELETE_WORD = re.compile(r"\brm\b|\brmdir\b|\bunlink\b|remove-item|\bdel\b|\berase\b|\brd\b")


def _norm(path: str) -> str:
    return path.strip().strip("'\"").replace("/", "\\").rstrip("\\").lower()


def _protected_paths() -> set[str]:
    home = Path.home()
    names = ["Documents", "Desktop", "Downloads", "Pictures", "Music", "Videos", "OneDrive", "AppData",
             "Bureau", "Téléchargements", "Images", "Musique", "Vidéos"]
    found = {_norm(str(home))} | {_norm(str(home / n)) for n in names}
    for key in _CSIDL:
        path = known_folder(key)
        if path:
            found.add(_norm(path))
    for onedrive in ("OneDrive",):
        for n in ("Documents", "Desktop", "Pictures", "Bureau", "Images"):
            found.add(_norm(str(home / onedrive / n)))
    return found


def _deletes_protected(text: str) -> bool:
    """Effacer un dossier perso entier (Documents, Bureau…) ou presque la racine : jamais."""
    if not _DELETE_WORD.search(text.lower()):
        return False
    protected = _protected_paths()
    for token in re.findall(r"\"[^\"]+\"|'[^']+'|\S+", text):
        if token.startswith("-"):
            continue
        path = _norm(token)
        if path in protected:
            return True
        # Windows : C:\, C:\Users, C:\Windows… (deux niveaux ou moins)
        if re.fullmatch(r"[a-z]:(\\[^\\]+)?", path) or re.fullmatch(r"[a-z]:\\users\\[^\\]+", path):
            return True
    return False


def signature_ok(typed: str, color: str = GREEN) -> bool:
    """La « signature » du mode magique : taper le mot au complet (o, y, ok ne suffisent pas).

    🟢 🟠 : « oui » (majuscules ou minuscules) — prouve qu'un humain a lu.
    🔴    : « OUI » en MAJUSCULES — une signature plus forte pour une commande dangereuse.
    ⛔    : rien ne l'autorise.
    """
    if not isinstance(typed, str) or color == FORBIDDEN:
        return False
    if color == RED:
        return typed.strip() == "OUI"
    return typed.strip().lower() == "oui"


def worst(colors: list[str]) -> str:
    """La couleur la plus sévère d'un plan : c'est elle qui décide de la signature."""
    order = [GREEN, ORANGE, RED, FORBIDDEN]
    return max(colors, key=order.index) if colors else GREEN


def signature_word(color: str) -> str:
    return "OUI" if color == RED else "oui"


# Verbes PowerShell : toute commande « Verbe-Nom » est vérifiée, même cachée dans un { bloc }.
_PS_VERBS = ("get|set|new|remove|start|stop|restart|invoke|add|clear|copy|move|rename|out|export|import|select|"
             "sort|where|measure|format|test|write|install|uninstall|enable|disable|update|register|unregister|"
             "send|connect|disconnect|mount|dismount|suspend|resume|wait|group|foreach|convertto|convertfrom|"
             "resolve|split|join|push|pop|enter|exit|grant|revoke|lock|unlock|backup|restore|reset|save|show|"
             "hide|edit|expand|compress|publish|request|block|unblock|protect|unprotect|use|debug|trace|read")
_PS_COMMAND = re.compile(rf"(?<![\w$.-])((?:{_PS_VERBS})-[a-z]+)(?![\w-])")


def _programs(command: str) -> list[list[str]]:
    """Les programmes appelés, morceau par morceau (| ; && ||)."""
    parts = re.split(r"\|\||&&|[|;\n]", command)
    found = []
    for part in parts:
        words = part.strip().split()
        while words and re.fullmatch(r"\w+=\S*", words[0]):   # VAR=valeur cmd
            words = words[1:]
        if not words:
            continue
        first = words[0]
        # Suite d'un bloc PowerShell (« -Recurse … », « e={… », « $_ … », « @{n=… ») : ce n'est
        # pas un programme. Les commandes Verbe-Nom cachées dedans sont vérifiées à part.
        if first.startswith(("-", "@", "$", "[", "(", "{", "}", ")")) or "=" in first:
            continue
        words[0] = os.path.basename(first).lower()
        found.append(words)
    for name in _PS_COMMAND.findall(command.lower()):
        found.append([name])
    return found


def classify(command: str) -> tuple[str, str]:
    """(couleur, raison) — prudente : dans le doute, c'est au moins orange."""
    text = command.strip()
    low = text.lower()
    if not text:
        return FORBIDDEN, "commande vide"
    if len(text) > MAX_COMMAND:
        return FORBIDDEN, "commande trop longue pour être relue"
    for pattern, reason in FORBIDDEN_PATTERNS:
        if re.search(pattern, low):
            return FORBIDDEN, reason
    # $true / $false / $null (ex. -Confirm:$false) ne sont pas des chemins : ils ne comptent pas.
    plain = re.sub(r"\$(true|false|null)\b", "", low)
    if _BROAD_DELETE.search(plain) or _deletes_protected(text):
        return FORBIDDEN, "effacerait trop large (dossier perso, racine ou étoile *)"
    if _DELETE_WORD.search(low) and trash_targets(text) is None:
        return FORBIDDEN, ("pour effacer, écris une commande simple avec le chemin complet "
                           "(ex. Remove-Item -LiteralPath \"C:\\…\\dossier\" -Recurse) : ios-ia l'envoie à la corbeille")
    for pattern, reason in RED_PATTERNS:
        if re.search(pattern, low):
            return RED, reason
    if re.search(r"(^|[^2])>>?\s*[^&\s]", text) or re.search(r"\btee\b", low) or "out-file" in low \
            or "set-content" in low or "add-content" in low:
        return ORANGE, "écrit dans un fichier"
    for words in _programs(text):
        name = words[0]
        if name not in READ_ONLY:
            return ORANGE, f"lance « {name} »"
        writing = WRITING_SUBCOMMANDS.get(name, set())
        if any(w in writing for w in words[1:3]):
            return ORANGE, f"« {name} {words[1]} » modifie le système"
        if name in {"sed"} and any(w.startswith("-i") for w in words[1:]):
            return ORANGE, "sed -i modifie un fichier"
        if name in {"curl", "wget"} and any(w in {"-o", "-O", "--output", "-d", "--data", "-X", "--upload-file"}
                                             for w in words[1:]):
            return ORANGE, "télécharge ou envoie des données"
        if name in {"python3", "pip"} and name == "python3" and not any(w in {"--version", "-V"} for w in words[1:]):
            return ORANGE, "lance un programme Python"
    return GREEN, "regarde seulement"


def shell_argv(command: str) -> list[str]:
    if os.name == "nt":
        # Sortie en UTF-8, sinon les accents arrivent brisés (« R�pertoire »). Ajouté APRÈS le
        # classement : la personne signe sa commande, ce préfixe ne change que l'affichage.
        utf8 = ("[Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
                "$OutputEncoding = [System.Text.Encoding]::UTF8; ")
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", utf8 + command]
    shell = shutil.which("bash") or "/bin/sh"
    return [shell, "-c", command]


def _kill(proc: subprocess.Popen) -> None:
    """Coupe la commande ET ce qu'elle a lancé."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, check=False)
        else:
            os.killpg(proc.pid, 9)
    except OSError:
        pass
    try:
        proc.kill()
    except OSError:
        pass


def run(command: str, timeout: int = TIMEOUT_S, should_stop=None, cage: dict | None = None) -> tuple[bool, str]:
    """Exécute la commande déjà SIGNÉE. Rien n'est lu au clavier ; durée et sortie limitées ;
    should_stop() est vérifié 5 fois par seconde (le bouton STOP)."""
    import tempfile
    import time

    env = os.environ.copy()
    local_bin = str(Path.home() / ".local" / "bin")
    if local_bin not in env.get("PATH", ""):
        env["PATH"] = local_bin + os.pathsep + env.get("PATH", "")
    env.pop("SUDO_ASKPASS", None)
    extra = {} if os.name == "nt" else {"start_new_session": True}
    with tempfile.TemporaryFile() as out:
        try:
            argv = cage_argv(command, cage) if cage and cage.get("ok") else shell_argv(command)
            proc = subprocess.Popen(argv, cwd=str(Path.home()), stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT, env=env, **extra)
        except OSError as exc:
            return False, f"Impossible de lancer la commande : {exc}"
        start = time.monotonic()
        while proc.poll() is None:
            if should_stop is not None and should_stop():
                _kill(proc)
                proc.wait()
                return False, "■ Arrêtée par toi : la commande a été coupée."
            if time.monotonic() - start > timeout:
                _kill(proc)
                proc.wait()
                return False, f"Arrêtée : la commande a dépassé {timeout} secondes."
            time.sleep(0.2)
        out.seek(0)
        output = out.read().decode("utf-8", errors="replace").strip() or "(aucune sortie)"
    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + f"\n… ({len(output) - MAX_OUTPUT} caractères de plus, coupés)"
    return proc.returncode == 0, output


# --- Corbeille : effacer = mettre à la corbeille (récupérable) --------------------------

_DELETE_PROGRAMS = {"rm", "rmdir", "del", "erase", "rd", "remove-item", "ri", "unlink"}
_DELETE_FLAG = re.compile(r"(-[\w:$]+|/[sqfa]|/s/q)$", re.I)


def trash_targets(command: str) -> list[Path] | None:
    """Si la commande efface SEULEMENT des fichiers précis, la liste de ces fichiers ; sinon None.

    ios-ia fait alors le travail lui-même en les envoyant à la corbeille, au lieu de
    laisser la commande effacer pour de bon.
    """
    text = command.strip()
    if re.search(r"[|;&<>`*?(){}\[\]]|\$(?!(true|false|null)\b)", text, re.I):
        return None
    tokens = re.findall(r'"[^"]*"|\'[^\']*\'|\S+', text)
    if not tokens or tokens[0].lower() not in _DELETE_PROGRAMS:
        return None
    paths = []
    for token in tokens[1:]:
        bare = token.strip("'\"")
        if token[0] not in "'\"" and _DELETE_FLAG.fullmatch(token) and not (os.name != "nt" and token.startswith("/")
                                                                              and len(token) > 3):
            continue
        if bare.lower() in {"-literalpath", "-path"}:
            continue
        path = Path(os.path.expanduser(bare))
        if not path.is_absolute():
            path = Path.home() / path
        paths.append(path)
    return paths or None


def _trash_windows(path: Path) -> None:
    import ctypes
    from ctypes import wintypes

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    FO_DELETE, FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOERRORUI = 3, 0x4, 0x10, 0x40, 0x400
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(path) + "\0", None,
                         FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code != 0 or op.fAnyOperationsAborted:
        raise OSError(f"la corbeille de Windows a refusé (code {code})")


def _trash_freedesktop(path: Path) -> None:
    """La corbeille Linux standard (celle que voit le gestionnaire de fichiers)."""
    from datetime import datetime
    from urllib.parse import quote

    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "Trash"
    files, info = base / "files", base / "info"
    files.mkdir(parents=True, exist_ok=True)
    info.mkdir(parents=True, exist_ok=True)
    name, n = path.name, 1
    while (files / name).exists() or (info / f"{name}.trashinfo").exists():
        n += 1
        name = f"{path.stem}.{n}{path.suffix}"
    (info / f"{name}.trashinfo").write_text(
        f"[Trash Info]\nPath={quote(str(path.resolve()))}\nDeletionDate={datetime.now():%Y-%m-%dT%H:%M:%S}\n",
        encoding="utf-8")
    try:
        shutil.move(str(path), str(files / name))
    except OSError:
        (info / f"{name}.trashinfo").unlink(missing_ok=True)
        raise


def to_trash(paths: list[Path]) -> tuple[bool, str]:
    lines, ok = [], True
    for path in paths:
        if not path.exists() and not path.is_symlink():
            ok = False
            lines.append(f"✗ introuvable : {path}")
            continue
        try:
            if os.name == "nt":
                _trash_windows(path)
            else:
                _trash_freedesktop(path)
            lines.append(f"🗑️ à la corbeille : {path}")
        except OSError as exc:
            ok = False
            lines.append(f"✗ {path} : {exc}")
    lines.append("Tu peux le récupérer dans la corbeille." if ok else "Rien n'a été effacé pour de bon.")
    return ok, "\n".join(lines)


# --- Règle du « trio mortel » -----------------------------------------------------------
# Un agent devient dangereux quand il a en même temps : des données privées, du contenu
# pas fiable, et un moyen d'envoyer vers l'extérieur. Si la conversation a touché du
# contenu pas fiable, ios-ia coupe le troisième morceau : plus de commandes réseau.

_NETWORK = re.compile(
    r"\b(curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod|scp|sftp|ftp|ssh|nc|ncat|netcat|telnet|"
    r"send-mailmessage|start-bitstransfer|bitsadmin|certutil|ollama\s+push|rsync\s+\S*::|"
    r"git\s+(push|clone|pull|fetch|remote)|python3?\s+-m\s+http|net\s+use|new-psdrive|mail|sendmail)\b", re.I)
_FETCH = re.compile(r"\b(curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod|git\s+(clone|pull|fetch)|"
                    r"start-bitstransfer)\b", re.I)
_DOWNLOADS = re.compile(r"downloads|t[ée]l[ée]chargements", re.I)


def touches_network(command: str) -> bool:
    return bool(_NETWORK.search(command))


def reads_untrusted(command: str) -> bool:
    """La sortie de cette commande vient du web ou d'un fichier téléchargé : pas fiable."""
    return bool(_FETCH.search(command)) or (bool(_DOWNLOADS.search(command))
                                            and bool(re.search(r"\b(cat|type|get-content|more|less|head|tail)\b",
                                                               command, re.I)))


def untrusted_message(text: str) -> bool:
    """Le message contient-il du contenu qui ne vient pas de la personne (texte collé, lien, fichier joint) ?"""
    if not isinstance(text, str):
        return False
    return (len(text) > 400 or bool(re.search(r"https?://|www\.", text, re.I))
            or bool(re.search(r"\[(fichier|joint|image|document)[^\]]*\]", text, re.I)))


# --- Défi de signature ---------------------------------------------------------------------

def challenge(color: str, targets: list[Path] | None, untrusted: bool = False) -> str:
    """Ce que la personne doit taper pour signer.

    🟢 🟠 → « oui » ; 🔴 qui efface → le NOM de ce qui sera effacé (on le lit pour le taper) ;
    autre 🔴, ou 🟠 après du contenu pas fiable → « OUI » en majuscules.
    """
    if color == RED and targets:
        return targets[0].name or str(targets[0])
    if color == RED or (untrusted and color == ORANGE):
        return "OUI"
    return "oui"


def challenge_ok(typed: str, expected: str) -> bool:
    if not isinstance(typed, str) or not expected:
        return False
    if expected == "oui":
        return typed.strip().lower() == "oui"
    return typed.strip().strip("«»\"' ") == expected


def touched_paths(command: str) -> list[str]:
    """Les chemins écrits dans la commande (pour montrer « ça touche à : … » avant de signer)."""
    found = []
    for token in re.findall(r'"[^"]+"|\'[^\']+\'|\S+', command):
        bare = token.strip("'\"")
        if (("\\" in bare or "/" in bare or bare.startswith("~")) and not bare.startswith("-")
                and not re.match(r"https?://", bare)) and bare not in found:
            found.append(bare)
    return found[:5]


# --- Plan en marche : étape en cours et bouton STOP ----------------------------------------

def _state_dir() -> Path:
    from .permissions import default_config_dir

    folder = default_config_dir()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def progress_path() -> Path:
    return _state_dir() / "magie-en-cours.json"


def stop_path() -> Path:
    return _state_dir() / "magie-stop"


def write_progress(step: int, total: int, command: str, color: str) -> None:
    import json
    import time

    try:
        progress_path().write_text(json.dumps({"etape": step, "total": total, "commande": command[:200],
                                               "couleur": color, "debut": time.time()}, ensure_ascii=False),
                                   encoding="utf-8")
    except OSError:
        pass


def read_progress() -> dict | None:
    import json

    try:
        data = json.loads(progress_path().read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def clear_progress() -> None:
    for path in (progress_path(), stop_path()):
        try:
            path.unlink()
        except OSError:
            pass


def request_stop() -> bool:
    """Le bouton STOP : demande au service de couper la commande en cours. Vrai si un plan tournait."""
    running = progress_path().exists()
    try:
        stop_path().write_text("stop", encoding="utf-8")
    except OSError:
        return False
    return running


def stop_requested() -> bool:
    return stop_path().exists()


# --- La cage (bac à sable) -------------------------------------------------------------------
# Sous Linux / LexOS / WSL2, la commande signée tourne dans bubblewrap : tout le système est en
# LECTURE SEULE, sauf les dossiers visés ; Internet est coupé, sauf si la commande en a besoin.
# Même si quelqu'un signe trop vite, la commande ne peut pas en faire plus que prévu.

def cage_tool() -> str | None:
    if os.name == "nt":
        return None
    return shutil.which("bwrap")


def cage_plan(command: str, color: str) -> dict:
    """Ce que la cage permettra : {"ok", "ecrit", "reseau", "pourquoi"}."""
    tool = cage_tool()
    network = touches_network(command)
    if tool is None:
        why = ("pas de cage sous Windows" if os.name == "nt"
               else "cage non installée (sudo apt install bubblewrap)")
        return {"ok": False, "ecrit": [], "reseau": network, "pourquoi": why}
    if color == GREEN:
        return {"ok": True, "ecrit": [], "reseau": network, "pourquoi": "lecture seulement"}
    if color == RED:
        return {"ok": False, "ecrit": [], "reseau": network, "pourquoi": "commande système (pas de cage possible)"}
    writable: list[Path] = []
    for raw in touched_paths(command):
        path = Path(os.path.expanduser(raw))
        if not path.is_absolute():
            continue
        target = path if path.is_dir() else path.parent
        while not target.exists() and target != target.parent:
            target = target.parent
        if target == Path("/") or target in writable:
            continue
        writable.append(target)
    if not writable:
        return {"ok": False, "ecrit": [], "reseau": network, "pourquoi": "aucun dossier précis dans la commande"}
    return {"ok": True, "ecrit": writable, "reseau": network, "pourquoi": "dossiers visés seulement"}


def cage_argv(command: str, plan: dict) -> list[str]:
    argv = [cage_tool() or "bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
            "--bind", "/tmp", "/tmp", "--die-with-parent", "--new-session"]   # /tmp reste utilisable
    for folder in plan["ecrit"]:
        argv += ["--bind", str(folder), str(folder)]
    if not plan["reseau"]:
        argv.append("--unshare-net")
    return argv + shell_argv(command)


def cage_label(plan: dict) -> str:
    if not plan["ok"]:
        return f"🔓 Sans cage : {plan['pourquoi']}."
    net = "avec Internet" if plan["reseau"] else "sans Internet"
    if not plan["ecrit"]:
        return f"🔒 Dans la cage : ne peut rien modifier, {net}."
    home = str(Path.home())
    where = ", ".join(str(p).replace(home, "~", 1) for p in plan["ecrit"])
    return f"🔒 Dans la cage : peut écrire seulement dans {where}, {net}."
