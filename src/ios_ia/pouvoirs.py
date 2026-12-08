"""Pouvoirs système d'ios-ia : diagnostic de l'ordinateur et rangement.

Ces fonctions sont appelées seulement par le courtier d'actions, jamais par
l'IA directement. Leurs résultats vont à l'utilisateur ; ils ne sont pas
renvoyés au cerveau IA (noms de processus, noms de fichiers…).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

from .apparence import default_config_dir

# --- 1. « Pourquoi mon ordi est lent ? » ------------------------------------


def _gpu_status() -> dict[str, Any] | None:
    """Lit la carte NVIDIA avec nvidia-smi, si elle est présente."""

    nvidia_smi = shutil.which("nvidia-smi")
    wsl_nvidia_smi = Path("/usr/lib/wsl/lib/nvidia-smi")  # WSL2 : outil fourni par Windows
    if not nvidia_smi and wsl_nvidia_smi.exists():
        nvidia_smi = str(wsl_nvidia_smi)
    if not nvidia_smi:
        return None
    try:
        completed = subprocess.run(
            [
                nvidia_smi,
                "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        )
        name, usage, used, total = [part.strip() for part in completed.stdout.splitlines()[0].split(",")]
        return {
            "name": name,
            "percent": float(usage),
            "memory_used_gb": float(used) / 1024,
            "memory_total_gb": float(total) / 1024,
        }
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def collect_status(top: int = 5) -> dict[str, Any]:
    """Mesure l'état de l'ordinateur (lecture seulement)."""

    import psutil

    processes: dict[str, dict[str, float]] = {}
    handles = list(psutil.process_iter(["name"]))
    for proc in handles:
        try:
            proc.cpu_percent(None)
        except (psutil.Error, OSError):
            pass
    cpu = psutil.cpu_percent(interval=0.6)
    cores = psutil.cpu_count() or 1
    for proc in handles:
        try:
            name = (proc.info.get("name") or "inconnu").removesuffix(".exe")
            memory = proc.memory_info().rss
            usage = proc.cpu_percent(None) / cores
        except (psutil.Error, OSError):
            continue
        entry = processes.setdefault(name, {"memory_gb": 0.0, "cpu": 0.0})
        entry["memory_gb"] += memory / 1024**3
        entry["cpu"] += usage

    memory = psutil.virtual_memory()
    disk_root = Path.home().anchor or "/"
    disk = psutil.disk_usage(disk_root)
    by_memory = sorted(processes.items(), key=lambda item: item[1]["memory_gb"], reverse=True)
    by_cpu = sorted(processes.items(), key=lambda item: item[1]["cpu"], reverse=True)
    return {
        "cpu_percent": cpu,
        "memory_percent": memory.percent,
        "memory_used_gb": (memory.total - memory.available) / 1024**3,
        "memory_total_gb": memory.total / 1024**3,
        "disk": disk_root,
        "disk_free_gb": disk.free / 1024**3,
        "disk_total_gb": disk.total / 1024**3,
        "top_memory": [{"name": n, **v} for n, v in by_memory[:top]],
        "top_cpu": [{"name": n, **v} for n, v in by_cpu[:top]],
        "gpu": _gpu_status(),
        "uptime_days": (time.time() - psutil.boot_time()) / 86400,
    }


def _go(value: float) -> str:
    return f"{value:.1f}".replace(".", ",") + " Go"


def diagnose(status: dict[str, Any]) -> list[str]:
    """Explique en mots simples ce qui ralentit l'ordinateur."""

    findings: list[str] = []
    top_memory = status.get("top_memory") or []
    top_cpu = status.get("top_cpu") or []
    if status["memory_percent"] >= 85:
        culprit = top_memory[0] if top_memory else None
        detail = f" {culprit['name']} en prend le plus ({_go(culprit['memory_gb'])})." if culprit else ""
        findings.append(
            "Ta mémoire est presque pleine : c'est probablement ça qui ralentit." + detail
        )
    if status["cpu_percent"] >= 85:
        culprit = top_cpu[0] if top_cpu else None
        detail = f" C'est {culprit['name']} qui l'utilise le plus." if culprit else ""
        findings.append("Ton processeur roule à fond." + detail)
    free_ratio = status["disk_free_gb"] / max(status["disk_total_gb"], 1)
    if status["disk_free_gb"] < 15 or free_ratio < 0.08:
        findings.append(
            "Ton disque est presque plein : Windows et Linux ralentissent quand il "
            "reste peu de place. Vide tes téléchargements ou ta corbeille."
        )
    gpu = status.get("gpu")
    if gpu and gpu["memory_used_gb"] >= 0.9 * gpu["memory_total_gb"]:
        names = {item["name"].lower() for item in top_memory}
        hint = (
            " Un modèle IA est chargé par Ollama : il se libère tout seul après quelques minutes."
            if any("ollama" in name for name in names)
            else ""
        )
        findings.append("La mémoire de ta carte graphique est presque pleine." + hint)
    uptime = status.get("uptime_days")
    if uptime is not None and uptime >= 3:
        findings.append(
            f"Ton ordi est allumé depuis {uptime:.0f} jours sans redémarrer : un "
            "redémarrage libère souvent la mémoire et règle bien des lenteurs."
        )
    if not findings:
        findings.append(
            "Rien d'anormal : ton ordi devrait rouler normalement. Si c'est lent, "
            "c'est peut-être Internet ou un seul programme."
        )
    return findings


def format_status(status: dict[str, Any]) -> str:
    lines = [
        "État de ton ordi :",
        f"• Processeur : {status['cpu_percent']:.0f} %",
        f"• Mémoire : {_go(status['memory_used_gb'])} sur {_go(status['memory_total_gb'])} "
        f"({status['memory_percent']:.0f} %)",
        f"• Disque {status['disk']} : {_go(status['disk_free_gb'])} libres sur "
        f"{_go(status['disk_total_gb'])}",
    ]
    gpu = status.get("gpu")
    if gpu:
        lines.append(
            f"• Carte graphique {gpu['name']} : {gpu['percent']:.0f} %, mémoire "
            f"{_go(gpu['memory_used_gb'])} sur {_go(gpu['memory_total_gb'])}"
        )
    top = [item for item in status.get("top_memory", []) if item["memory_gb"] >= 0.05]
    if top:
        lines.append("Ce qui prend le plus de mémoire :")
        lines.extend(f"   {item['name']} : {_go(item['memory_gb'])}" for item in top)
    lines.append("Diagnostic :")
    lines.extend(f"   {finding}" for finding in diagnose(status))
    return "\n".join(lines)


StatusCollector = Callable[[], dict[str, Any]]


# --- 2. « Range mes téléchargements » ---------------------------------------

CATEGORIES: dict[str, set[str]] = {
    "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg", ".ico"},
    "Documents": {".pdf", ".doc", ".docx", ".odt", ".txt", ".rtf", ".md",
                  ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx", ".odp", ".epub"},
    "Vidéos": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".wmv"},
    "Musique": {".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac"},
    "Archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".xz", ".iso"},
    "Programmes": {".exe", ".msi", ".apk", ".deb", ".rpm", ".appimage"},
    "Code": {".py", ".js", ".ts", ".html", ".css", ".json", ".sh", ".ps1", ".bat"},
}
# Téléchargements en cours ou fichiers système : jamais déplacés.
SKIPPED_SUFFIXES = {".crdownload", ".part", ".partial", ".tmp", ".download", ".opdownload"}
SKIPPED_NAMES = {"desktop.ini", "thumbs.db"}
RECENT_SECONDS = 120


def default_downloads_dir() -> Path:
    override = os.getenv("IOS_IA_DOWNLOADS")
    return Path(override).expanduser() if override else Path.home() / "Downloads"


def _category(path: Path) -> str | None:
    suffix = path.suffix.lower()
    for name, suffixes in CATEGORIES.items():
        if suffix in suffixes:
            return name
    return None


def _free_destination(target: Path, taken: set[Path]) -> Path:
    candidate, number = target, 2
    while candidate.exists() or candidate in taken:
        candidate = target.with_name(f"{target.stem} ({number}){target.suffix}")
        number += 1
    return candidate


def plan_downloads(folder: Path, now: float | None = None) -> list[tuple[Path, Path]]:
    """Calcule le rangement sans rien déplacer.

    Seuls les fichiers directement dans le dossier sont touchés ; les dossiers,
    raccourcis, fichiers cachés, téléchargements en cours, fichiers modifiés
    dans les 2 dernières minutes et types inconnus restent en place.
    """

    now = time.time() if now is None else now
    plan: list[tuple[Path, Path]] = []
    taken: set[Path] = set()
    try:
        entries = sorted(folder.iterdir(), key=lambda item: item.name.lower())
    except OSError:
        return []
    for entry in entries:
        try:
            if entry.is_symlink() or not entry.is_file():
                continue
            if entry.name.startswith(".") or entry.name.lower() in SKIPPED_NAMES:
                continue
            if entry.suffix.lower() in SKIPPED_SUFFIXES:
                continue
            if now - entry.stat().st_mtime < RECENT_SECONDS:
                continue
        except OSError:
            continue
        category = _category(entry)
        if category is None:
            continue
        target = _free_destination(folder / category / entry.name, taken)
        taken.add(target)
        plan.append((entry, target))
    return plan


def summarize_plan(plan: list[tuple[Path, Path]]) -> str:
    counts: dict[str, int] = {}
    for _source, target in plan:
        counts[target.parent.name] = counts.get(target.parent.name, 0) + 1
    detail = ", ".join(f"{name} : {count}" for name, count in sorted(counts.items()))
    return f"{len(plan)} fichier(s) à ranger ({detail}). Rien n'est effacé, et c'est annulable."


def receipts_dir() -> Path:
    return default_config_dir() / "rangements"


def apply_plan(plan: list[tuple[Path, Path]], receipts: Path | None = None) -> tuple[int, Path]:
    """Déplace les fichiers et écrit un reçu pour pouvoir tout annuler."""

    receipts = receipts or receipts_dir()
    moved: list[dict[str, str]] = []
    for source, target in plan:
        if not source.is_file() or target.exists():
            continue
        target.parent.mkdir(exist_ok=True)
        shutil.move(str(source), str(target))
        moved.append({"de": str(source), "vers": str(target)})
    receipts.mkdir(parents=True, exist_ok=True)
    receipt = receipts / f"rangement-{datetime.now():%Y%m%d-%H%M%S-%f}.json"
    receipt.write_text(json.dumps(moved, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(moved), receipt


def latest_receipt(receipts: Path | None = None) -> Path | None:
    receipts = receipts or receipts_dir()
    try:
        candidates = sorted(receipts.glob("rangement-*.json"))
    except OSError:
        return None
    return candidates[-1] if candidates else None


def undo_receipt(receipt: Path) -> int:
    """Remet chaque fichier à sa place d'origine, sans jamais écraser."""

    moves = json.loads(receipt.read_text(encoding="utf-8"))
    restored = 0
    for move in reversed(moves):
        source, target = Path(move["de"]), Path(move["vers"])
        if target.is_file() and not source.exists():
            shutil.move(str(target), str(source))
            restored += 1
            try:
                target.parent.rmdir()  # Seulement si le dossier est devenu vide.
            except OSError:
                pass
    receipt.rename(receipt.with_suffix(".annule"))
    return restored


# --- 3. Dossiers personnels : ouvrir, chercher, trouver les gros fichiers ----

PERSONAL_FOLDERS = {
    "telechargements": "Downloads",
    "documents": "Documents",
    "images": "Pictures",
    "bureau": "Desktop",
    "videos": "Videos",
    "musique": "Music",
}
FOLDER_ALIASES = {
    "downloads": "telechargements", "telechargement": "telechargements",
    "document": "documents", "photos": "images", "image": "images", "pictures": "images",
    "desktop": "bureau", "video": "videos", "films": "videos", "music": "musique",
}
SEARCH_TIME_LIMIT = 6.0
MAX_SCANNED = 60_000


def _plain(text: str) -> str:
    import unicodedata

    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def personal_folder(name: str, home: Path | None = None) -> Path | None:
    """Chemin d'un dossier personnel connu (jamais un chemin fourni par l'IA)."""

    home = home or Path.home()
    key = _plain(name).strip().replace(" ", "")
    key = FOLDER_ALIASES.get(key, key)
    folder = PERSONAL_FOLDERS.get(key)
    if folder is None:
        return None
    candidates = [home / folder]
    if folder in {"Desktop", "Documents", "Pictures"}:
        candidates.insert(0, home / "OneDrive" / folder)  # Windows avec OneDrive
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def search_roots(home: Path | None = None) -> list[Path]:
    roots, seen = [], set()
    for name in PERSONAL_FOLDERS:
        folder = personal_folder(name, home)
        if folder and folder.resolve() not in seen:
            seen.add(folder.resolve())
            roots.append(folder)
    return roots


def _walk(roots: list[Path], max_depth: int = 5):
    """Parcourt les dossiers personnels, sans fichiers cachés, avec limites."""

    started, scanned = time.monotonic(), 0
    for root in roots:
        base_depth = len(root.parts)
        for current, dirs, files in os.walk(root, followlinks=False):
            if len(Path(current).parts) - base_depth >= max_depth:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in {"node_modules", "__pycache__", ".git"}]
            for name in files:
                if name.startswith("."):
                    continue
                scanned += 1
                if scanned > MAX_SCANNED or time.monotonic() - started > SEARCH_TIME_LIMIT:
                    return
                yield Path(current) / name


def _size(value: float) -> str:
    if value >= 1024**3:
        return f"{value / 1024**3:.1f} Go".replace(".", ",")
    return f"{value / 1024**2:.0f} Mo"


STOP_WORDS = {"mon", "ma", "mes", "le", "la", "les", "de", "du", "des", "un", "une",
              "fichier", "fichiers", "document", "trouve", "trouver", "cherche",
              "chercher", "moi", "ou", "est", "sont", "l", "d", "a", "pour", "dans"}


def find_files(query: str, roots: list[Path], limit: int = 15) -> list[Path]:
    words = [w for w in _plain(query).replace("'", " ").split() if w not in STOP_WORDS]
    if not words:
        return []
    matches = []
    for path in _walk(roots):
        name = _plain(path.name)
        if all(word in name for word in words):
            matches.append(path)
    def mtime(item: Path) -> float:
        try:
            return item.stat().st_mtime
        except OSError:
            return 0.0
    return sorted(matches, key=mtime, reverse=True)[:limit]


def biggest_files(roots: list[Path], limit: int = 10, minimum: int = 50 * 1024**2) -> list[tuple[Path, int]]:
    found = []
    for path in _walk(roots):
        try:
            if path.is_symlink():
                continue
            size = path.stat().st_size
        except OSError:
            continue
        if size >= minimum:
            found.append((path, size))
    return sorted(found, key=lambda item: item[1], reverse=True)[:limit]


def open_folder(path: Path) -> str | None:
    """Ouvre un dossier dans l'explorateur. Retourne None si c'est réussi."""

    try:
        if os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
            return None
        opener = shutil.which("xdg-open") or shutil.which("open")
        if not opener:
            return "Aucun explorateur de fichiers trouvé."
        subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return None
    except OSError as exc:
        return f"Impossible d'ouvrir le dossier : {exc}"


# --- 4. Commandes de LexOS Pro ---------------------------------------------

LEXOS_COMMANDS = {"lexos-brightness", "lexos-capture"}


def _run(argv: list[str]) -> tuple[bool, str]:
    try:
        completed = subprocess.run(argv, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    detail = (completed.stderr or completed.stdout or "").strip()[:150]
    return completed.returncode == 0, detail


def _brightness_fallback(level: str) -> str | None:
    """Sans LexOS Pro : assombrissement logiciel avec xrandr (écrans branchés)."""

    xrandr = shutil.which("xrandr")
    if not xrandr:
        return "Ni lexos-brightness ni xrandr ne sont disponibles sur ce système."
    try:
        listing = subprocess.run([xrandr, "--query"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        return f"xrandr ne répond pas : {exc}"
    outputs = [line.split()[0] for line in listing.splitlines() if " connected" in line]
    if not outputs:
        return "Aucun écran trouvé par xrandr."
    value = f"{int(level) / 100:.2f}"
    for name in outputs:
        ok, detail = _run([xrandr, "--output", name, "--brightness", value])
        if not ok:
            return f"xrandr a refusé : {detail}"
    return None


def _is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def running_in_wsl() -> bool:
    """Vrai dans WSL (ex. le Portail LexOS derrière Windows)."""

    try:
        return "microsoft" in Path("/proc/version").read_text(encoding="utf-8").lower()
    except OSError:
        return False


def verify_brightness(level: int) -> bool | None:
    """Relit la luminosité avec xrandr.

    True : l'écran l'a appliquée. False : l'écran est resté pareil.
    None : impossible de vérifier (écran virtuel, TV, pas de xrandr).
    """

    xrandr = shutil.which("xrandr")
    if not xrandr:
        return None
    try:
        verbose = subprocess.run([xrandr, "--verbose"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    readings = [
        float(line.split(":", 1)[1])
        for line in verbose.splitlines()
        if line.strip().startswith("Brightness:") and _is_number(line.split(":", 1)[1].strip())
    ]
    if not readings:
        return None
    return any(abs(reading - level / 100) < 0.02 for reading in readings)


def _capture_fallback() -> str | None:
    """Sans LexOS Pro : outil de capture de XFCE, GNOME ou ImageMagick."""

    folder = Path.home() / "Images"
    folder.mkdir(exist_ok=True)
    target = folder / f"capture-{datetime.now():%Y%m%d-%H%M%S}.png"
    for tool, argv in (
        ("xfce4-screenshooter", ["--fullscreen", "--save", str(target)]),
        ("gnome-screenshot", ["-f", str(target)]),
        ("import", ["-window", "root", str(target)]),
    ):
        executable = shutil.which(tool)
        if executable:
            ok, detail = _run([executable, *argv])
            return None if ok else f"{tool} a refusé : {detail}"
    return "Aucun outil de capture d'écran trouvé (xfce4-screenshooter, gnome-screenshot ou ImageMagick)."


def run_lexos_command(argv: list[str]) -> str | None:
    """Lance une commande LexOS de la liste fixe. Retourne None si c'est réussi.

    Hors de LexOS Pro (ex. Portail WSL avec XFCE), passe aux outils Linux de base.
    """

    if not argv or argv[0] not in LEXOS_COMMANDS:
        return "Commande LexOS refusée."
    executable = shutil.which(argv[0])
    if executable is None:
        if argv[0] == "lexos-brightness":
            return _brightness_fallback(argv[1])
        if argv[0] == "lexos-capture":
            return _capture_fallback()
        return "Cette commande n'existe que dans LexOS Pro (introuvable sur ce système)."
    ok, detail = _run([executable, *argv[1:]])
    return None if ok else "LexOS a refusé la commande" + (f" : {detail}" if detail else ".")


# --- 5. Infos système en direct (barre du bureau ios-ia) ----------------------


_GPU_CACHE: dict[str, float | None] = {"t": -1e9, "valeur": None}


def _gpu_temperature() -> float | None:
    """Lue au plus toutes les 30 secondes : nvidia-smi est un programme à lancer."""
    if time.monotonic() - _GPU_CACHE["t"] < 30:
        return _GPU_CACHE["valeur"]
    _GPU_CACHE["t"] = time.monotonic()
    _GPU_CACHE["valeur"] = _lire_gpu()
    return _GPU_CACHE["valeur"]


def _lire_gpu() -> float | None:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi and Path("/usr/lib/wsl/lib/nvidia-smi").exists():
        nvidia_smi = "/usr/lib/wsl/lib/nvidia-smi"
    if not nvidia_smi:
        return None
    try:
        out = subprocess.run([nvidia_smi, "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=4, check=True).stdout
        return float(out.splitlines()[0].strip())
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def _cpu_temperature() -> float | None:
    """Température du processeur, si le système la donne (Linux natif ; pas WSL ni Windows)."""

    import psutil

    reader = getattr(psutil, "sensors_temperatures", None)
    if reader is None:
        return None
    try:
        sensors = reader() or {}
    except (OSError, RuntimeError):
        return None
    for key in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "acpitz"):
        for entry in sensors.get(key, []):
            if entry.current:
                return float(entry.current)
    return None


def quick_stats() -> dict[str, Any]:
    """Mesure légère, pour un rafraîchissement toutes les quelques secondes."""

    import psutil

    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(Path.home().anchor or "/")
    return {
        "cpu": psutil.cpu_percent(interval=None),
        "memory": memory.percent,
        "disk_free_gb": disk.free / 1024**3,
        "cpu_temp": _cpu_temperature(),
        "gpu_temp": _gpu_temperature(),
    }


def format_quick_stats(stats: dict[str, Any]) -> str:
    parts = [
        f"Processeur {stats['cpu']:.0f} %",
        f"Mémoire {stats['memory']:.0f} %",
        f"Disque {_go(stats['disk_free_gb'])} libres",
    ]
    if stats.get("cpu_temp") is not None:
        parts.append(f"CPU {stats['cpu_temp']:.0f} °C")
    if stats.get("gpu_temp") is not None:
        parts.append(f"Carte graphique {stats['gpu_temp']:.0f} °C")
    return "   ·   ".join(parts)


# --- 6. ios-ia te prévient (alertes douces, jamais d'action toute seule) -------

ALERT_RULES = (
    # (clé, test, message, action proposée, libellé de l'action)
    ("disque", lambda s: s.get("disk_free_gb", 999) < 10,
     "Ton disque est presque plein ({disk_free_gb:.0f} Go libres).", "biggest_files", "Voir les plus gros fichiers"),
    ("memoire", lambda s: s.get("memory", 0) >= 92,
     "Ta mémoire est presque pleine ({memory:.0f} %).", "system_status", "Voir ce qui prend de la place"),
    ("gpu", lambda s: (s.get("gpu_temp") or 0) >= 85,
     "Ta carte graphique est très chaude ({gpu_temp:.0f} °C).", "system_status", "Voir l'état de l'ordi"),
    ("cpu-chaud", lambda s: (s.get("cpu_temp") or 0) >= 90,
     "Ton processeur est très chaud ({cpu_temp:.0f} °C).", "system_status", "Voir l'état de l'ordi"),
)


class AlertWatcher:
    """Décide quand prévenir, sans jamais répéter la même alerte trop souvent.

    Une alerte ne fait RIEN toute seule : elle propose une action, que la
    personne choisit (et qui passe par ses permissions, comme toujours).
    Le processeur à 100 % doit DURER (3 mesures de suite) avant d'alerter.
    """

    def __init__(self, cooldown_s: float = 30 * 60, clock=time.monotonic) -> None:
        self.cooldown_s = cooldown_s
        self.clock = clock
        self.last: dict[str, float] = {}
        self.busy = 0

    def check(self, stats: dict[str, Any]) -> list[dict[str, str]]:
        found = []
        self.busy = self.busy + 1 if stats.get("cpu", 0) >= 95 else 0
        rules = list(ALERT_RULES)
        if self.busy >= 3:
            rules.append(("cpu", lambda s: True, "Ton processeur travaille à fond depuis un moment.",
                          "system_status", "Voir ce qui le ralentit"))
        now = self.clock()
        for key, test, message, action, label in rules:
            try:
                active = test(stats)
            except (TypeError, ValueError):
                active = False
            if not active:
                continue
            if now - self.last.get(key, -1e12) < self.cooldown_s:
                continue
            self.last[key] = now
            found.append({"key": key, "message": message.format(**{k: v or 0 for k, v in stats.items()}),
                          "action": action, "label": label})
        return found
