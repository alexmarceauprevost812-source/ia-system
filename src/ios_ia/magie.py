"""Le mode magique : Claude propose une vraie commande, TOI tu valides, ios-ia l'exécute.

Règles (étape 1) :
* seulement quand le cerveau est CLAUDE — l'IA locale (Ollama, modèles modifiés)
  garde les pouvoirs connus et ne peut jamais proposer de commande ;
* désactivé par défaut : on l'active dans les Réglages (ou ios-ia --mode-magique oui) ;
* CHAQUE commande est montrée et demande ta permission, même si le fichier de
  permissions dit « allow » ;
* chaque commande est classée : 🟢 lecture seulement · 🟠 modifie quelque chose ·
  🔴 dangereuse — les rouges sont refusées pour l'instant (étape 2 : double
  confirmation) ;
* jamais de sudo caché : une commande avec sudo/su/pkexec est rouge ;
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

GREEN, ORANGE, RED = "vert", "orange", "rouge"
LABELS = {GREEN: "🟢 lecture seulement", ORANGE: "🟠 modifie quelque chose", RED: "🔴 dangereuse"}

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
    "where-object",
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

# Toujours ROUGE : effacer, formater, toucher au système, droits d'administrateur,
# exécuter du code téléchargé, arrêter l'ordinateur…
RED_PATTERNS = [
    (r"\b(sudo|su|pkexec|doas|runas)\b", "demande les droits d'administrateur"),
    (r"\brm\b|\brmdir\b|\bunlink\b|\bshred\b|\bwipe\b|remove-item|\bdel\b|\berase\b|\brd\b",
     "efface des fichiers"),
    (r"\bmkfs|\bfdisk\b|\bparted\b|\bdd\b|\bformat(-volume)?\b|\bdiskpart\b|clear-disk", "touche aux disques"),
    (r"\b(shutdown|reboot|poweroff|halt|init\s+[06]|restart-computer|stop-computer)\b", "arrête ou redémarre"),
    (r"\b(chmod|chown|chgrp)\b[^;|&]*\s-\w*[rR]|\b(icacls|takeown)\b|\bchmod\b[^;|&]*\s/\s*$", "change les droits de beaucoup de fichiers"),
    (r"\b(curl|wget|iwr|invoke-webrequest|irm|invoke-restmethod)\b[^|]*\|\s*(sh|bash|zsh|iex|python)",
     "exécute du code téléchargé"),
    (r"\b(iex|invoke-expression)\b|\beval\b|base64\s+-d|frombase64string", "exécute du code caché"),
    (r">\s*/dev/(sd|nvme|hd)|>\s*/etc/|>\s*/boot/|/etc/(passwd|shadow|sudoers)", "écrit dans le système"),
    (r":\(\)\s*\{|\bfork\s*bomb", "bloquerait l'ordinateur"),
    (r"\bcrontab\b|\bat\s+(now|\d)|set-executionpolicy|reg(\.exe)?\s+(add|delete)|new-itemproperty|set-itemproperty",
     "change le démarrage ou le registre"),
    (r"\b(kill|killall|pkill|stop-process|taskkill)\b", "ferme des programmes"),
    (r"\b(mv|move|move-item|ren|rename-item)\b[^;|&]*\s(/|~/?$|c:\\\\?\s*$)", "déplace vers la racine du système"),
    (r"~/\.ssh|\.ssh/|id_rsa|\.gnupg|/\.aws/|\.env\b|credentials|password|passwd|token", "touche à des secrets"),
]


def signature_ok(typed: str) -> bool:
    """La « signature » du mode magique : taper le mot oui au complet (o, y, ok ne suffisent pas).

    Majuscules ou minuscules : les deux sont acceptées. Taper le mot au complet suffit à
    prouver qu'un humain a lu ; les MAJUSCULES seront réservées aux commandes 🔴 (étape 2).
    """
    return isinstance(typed, str) and typed.strip().lower() == "oui"


def _programs(command: str) -> list[list[str]]:
    """Les programmes appelés, morceau par morceau (| ; && ||)."""
    parts = re.split(r"\|\||&&|[|;\n]", command)
    found = []
    for part in parts:
        words = part.strip().split()
        while words and re.fullmatch(r"\w+=\S*", words[0]):   # VAR=valeur cmd
            words = words[1:]
        if words:
            words[0] = os.path.basename(words[0]).lower()
            found.append(words)
    return found


def classify(command: str) -> tuple[str, str]:
    """(couleur, raison) — prudente : dans le doute, c'est au moins orange."""
    text = command.strip()
    low = text.lower()
    if not text:
        return RED, "commande vide"
    if len(text) > MAX_COMMAND:
        return RED, "commande trop longue pour être relue"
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
        if name in {"find"} and any(w in {"-delete", "-exec", "-execdir", "-ok"} for w in words[1:]):
            return RED, "find qui efface ou exécute"
        if name in {"curl", "wget"} and any(w in {"-o", "-O", "--output", "-d", "--data", "-X", "--upload-file"}
                                             for w in words[1:]):
            return ORANGE, "télécharge ou envoie des données"
        if name in {"python3", "pip"} and name == "python3" and not any(w in {"--version", "-V"} for w in words[1:]):
            return ORANGE, "lance un programme Python"
    return GREEN, "regarde seulement"


def shell_argv(command: str) -> list[str]:
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
    shell = shutil.which("bash") or "/bin/sh"
    return [shell, "-c", command]


def run(command: str, timeout: int = TIMEOUT_S) -> tuple[bool, str]:
    """Exécute la commande déjà VALIDÉE. Rien n'est lu au clavier ; durée et sortie limitées."""
    env = os.environ.copy()
    local_bin = str(Path.home() / ".local" / "bin")
    if local_bin not in env.get("PATH", ""):
        env["PATH"] = local_bin + os.pathsep + env.get("PATH", "")
    env.pop("SUDO_ASKPASS", None)
    try:
        done = subprocess.run(shell_argv(command), cwd=str(Path.home()), stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, env=env, check=False)
    except subprocess.TimeoutExpired:
        return False, f"Arrêtée : la commande a dépassé {timeout} secondes."
    except OSError as exc:
        return False, f"Impossible de lancer la commande : {exc}"
    output = (done.stdout or "") + (("\n" + done.stderr) if done.stderr.strip() else "")
    output = output.strip() or "(aucune sortie)"
    if len(output) > MAX_OUTPUT:
        output = output[:MAX_OUTPUT] + f"\n… ({len(output) - MAX_OUTPUT} caractères de plus, coupés)"
    return done.returncode == 0, output
