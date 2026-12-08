"""Chercher ses fichiers par le sens, en mots de tous les jours.

« la photo du camion de l'hiver passé », « mon CV », « les vidéos de la semaine
dernière » : on comprend le GENRE de fichier, la PÉRIODE et les MOTS (avec des
mots proches), puis on cherche dans le nom, le dossier et — pour les documents
texte — le contenu. Tout reste sur l'ordinateur ; rien n'est modifié.

Ce que ça ne fait pas (encore) : reconnaître ce qu'il y a DANS une photo. Une
photo nommée IMG_4521.jpg se retrouve par sa date et son genre, pas par son sujet.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import time
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

from . import pouvoirs

KINDS = {
    "image": {".png", ".jpg", ".jpeg", ".webp", ".heic", ".gif", ".bmp", ".tif", ".tiff"},
    "video": {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"},
    "musique": {".mp3", ".ogg", ".flac", ".wav", ".m4a", ".opus"},
    "document": {".pdf", ".txt", ".md", ".odt", ".docx", ".doc", ".rtf", ".xlsx", ".ods", ".csv",
                 ".pptx", ".odp", ".html"},
}
KIND_WORDS = {
    "image": ("photo", "photos", "image", "images", "capture", "captures", "selfie", "screenshot"),
    "video": ("video", "videos", "film", "films", "clip", "clips"),
    "musique": ("musique", "musiques", "chanson", "chansons", "audio", "mp3"),
    "document": ("document", "documents", "doc", "pdf", "texte", "textes", "lettre", "lettres", "papier", "papiers"),
}
KIND_LABELS = {"image": "photos", "video": "vidéos", "musique": "musique", "document": "documents"}

# Des mots proches, pour ne pas dépendre du nom exact du fichier.
SYNONYMS = {
    "camion": ("truck", "remorque", "trailer", "semi", "van"),
    "voiture": ("auto", "char", "car"),
    "facture": ("invoice", "recu", "receipt", "bill", "compte"),
    "recu": ("facture", "receipt"),
    "cv": ("curriculum", "resume"),
    "chien": ("dog", "chiot", "puppy"),
    "maison": ("house", "home", "chalet"),
    "noel": ("christmas", "xmas", "fetes"),
    "fete": ("party", "anniversaire", "birthday"),
    "anniversaire": ("birthday", "fete"),
    "bois": ("foret", "forest", "billots", "wood"),
    "neige": ("snow", "hiver"),
    "impots": ("taxes", "rapport", "declaration"),
    "contrat": ("contract", "entente", "bail"),
    "lexos": ("ti-lex", "tilex"),
}

STOP_WORDS = pouvoirs.STOP_WORDS | {
    "ai", "j", "que", "qui", "avec", "sur", "en", "au", "aux", "ce", "cet", "cette", "ces", "fait", "faite",
    "pris", "prise", "prises", "ton", "ta", "tes", "toutes", "tous", "tout", "derniere", "dernier", "passe",
    "passee", "semaine", "mois", "annee", "an", "hier", "aujourd", "hui", "aujourdhui", "ete", "hiver",
    "printemps", "automne", "trouve", "trouves", "retrouve", "montre", "affiche", "ou", "je", "veux", "voir",
    "quand", "il", "y", "the", "and", "of",
} | {w for words in KIND_WORDS.values() for w in words}

MONTHS = ("janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre",
          "octobre", "novembre", "decembre")
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".html", ".json"}
ZIP_TEXT = {".docx": "word/document.xml", ".odt": "content.xml", ".pptx": "ppt/slides/slide1.xml",
            ".odp": "content.xml"}
MAX_READ = 2 * 1024 * 1024        # on ne lit jamais plus de 2 Mo d'un document
CONTENT_BUDGET_S = 4.0


@dataclass
class Demande:
    kind: str | None = None
    start: date | None = None
    end: date | None = None
    words: list[str] = field(default_factory=list)
    period_label: str = ""

    def describe(self) -> str:
        parts = []
        if self.kind:
            parts.append(KIND_LABELS[self.kind])
        if self.period_label:
            parts.append(self.period_label)
        if self.words:
            parts.append("« " + " ".join(self.words) + " »")
        return ", ".join(parts) or "tout"


# --- Comprendre la demande --------------------------------------------------------


def _season(name: str, year: int) -> tuple[date, date]:
    return {
        "hiver": (date(year - 1, 12, 1), date(year, 3, 20)),
        "printemps": (date(year, 3, 20), date(year, 6, 21)),
        "ete": (date(year, 6, 21), date(year, 9, 22)),
        "automne": (date(year, 9, 22), date(year, 12, 21)),
    }[name]


def parse(text: str, today: date | None = None) -> Demande:
    today = today or date.today()
    plain = pouvoirs._plain(text).replace("'", " ").replace("’", " ")
    plain = re.sub(r"[^\w\s/-]", " ", plain)
    demande = Demande()

    for kind, words in KIND_WORDS.items():
        if re.search(r"\b(" + "|".join(words) + r")\b", plain):
            demande.kind = kind
            break

    def window(start: date, end: date, label: str) -> None:
        demande.start, demande.end, demande.period_label = start, end, label

    if re.search(r"\baujourd ?hui\b", plain):
        window(today, today, "aujourd'hui")
    elif re.search(r"\bhier\b", plain):
        window(today - timedelta(days=1), today - timedelta(days=1), "hier")
    elif re.search(r"\b(cette|la) semaine\b(?! (passee|derniere))", plain) and "semaine passee" not in plain \
            and "semaine derniere" not in plain:
        window(today - timedelta(days=today.weekday()), today, "cette semaine")
    elif re.search(r"\bsemaine (passee|derniere)\b|\bderniere semaine\b", plain):
        monday = today - timedelta(days=today.weekday() + 7)
        window(monday, monday + timedelta(days=6), "la semaine passée")
    elif re.search(r"\bce mois\b", plain):
        window(today.replace(day=1), today, "ce mois-ci")
    elif re.search(r"\bmois (passe|dernier)\b|\bdernier mois\b", plain):
        last = today.replace(day=1) - timedelta(days=1)
        window(last.replace(day=1), last, "le mois passé")
    elif re.search(r"\bcette annee\b", plain):
        window(date(today.year, 1, 1), today, f"en {today.year}")
    elif re.search(r"\b(l )?annee (passee|derniere)\b", plain):
        window(date(today.year - 1, 1, 1), date(today.year - 1, 12, 31), f"en {today.year - 1}")
    else:
        season = re.search(r"\b(hiver|printemps|ete|automne)( (passe|dernier))?\b", plain)
        month = re.search(r"\b(?:en |de |d )?(" + "|".join(MONTHS) + r")\b(?: (\d{4}))?", plain)
        year = re.search(r"\b(20\d\d|19\d\d)\b", plain)
        if season and not re.search(r"\bete (fait|faite|pris|prise)", plain):
            name, past = season.group(1), bool(season.group(2))
            start, end = _season(name, today.year + (1 if name == "hiver" and today.month == 12 else 0))
            if past or start > today:
                start, end = _season(name, today.year - (0 if name == "hiver" and today.month == 12 else 1))
            label = {"ete": "l'été", "hiver": "l'hiver", "printemps": "le printemps", "automne": "l'automne"}[name]
            window(start, min(end, today), f"{label} {start.year if name != 'hiver' else f'{start.year}-{end.year}'}")
        elif month:
            m = MONTHS.index(month.group(1)) + 1
            y = int(month.group(2)) if month.group(2) else (today.year if m <= today.month else today.year - 1)
            nxt = date(y + (m == 12), m % 12 + 1, 1)
            window(date(y, m, 1), nxt - timedelta(days=1), f"en {MONTHS[m - 1]} {y}")
        elif year:
            y = int(year.group(1))
            window(date(y, 1, 1), date(y, 12, 31), f"en {y}")

    words = [w for w in re.findall(r"[a-z0-9][a-z0-9-]+", plain) if w not in STOP_WORDS and w not in MONTHS
             and not re.fullmatch(r"(19|20)\d\d", w)]
    demande.words = list(dict.fromkeys(words))[:6]
    return demande


# --- Chercher -----------------------------------------------------------------------


def _read_text(path: Path) -> str:
    suffix = path.suffix.lower()
    try:
        if path.stat().st_size > 40 * 1024 * 1024:
            return ""
        if suffix in TEXT_SUFFIXES:
            with path.open("rb") as handle:
                return handle.read(MAX_READ).decode("utf-8", "ignore")
        if suffix in ZIP_TEXT:
            with zipfile.ZipFile(path) as archive:
                raw = archive.read(ZIP_TEXT[suffix])[:MAX_READ].decode("utf-8", "ignore")
            return re.sub(r"<[^>]+>", " ", raw)
        if suffix == ".pdf" and shutil.which("pdftotext"):
            out = subprocess.run(["pdftotext", "-l", "5", str(path), "-"], capture_output=True, timeout=4,
                                 check=False).stdout
            return out[:MAX_READ].decode("utf-8", "ignore")
    except (OSError, zipfile.BadZipFile, KeyError, subprocess.SubprocessError):
        return ""
    return ""


def search(demande: Demande, roots: list[Path], limit: int = 12) -> list[tuple[Path, float, str]]:
    """[(fichier, date de modification, pourquoi)] du plus pertinent au moins pertinent."""

    groups = [(w, (w,) + SYNONYMS.get(w, ())) for w in demande.words]
    allowed = KINDS.get(demande.kind) if demande.kind else None
    start = datetime.combine(demande.start, datetime.min.time()).timestamp() if demande.start else None
    end = datetime.combine(demande.end, datetime.max.time()).timestamp() if demande.end else None
    results, read_budget = [], time.monotonic() + CONTENT_BUDGET_S
    for path in pouvoirs._walk(roots):
        suffix = path.suffix.lower()
        if allowed and suffix not in allowed:
            continue
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if (start and mtime < start) or (end and mtime > end):
            continue
        name, folder = pouvoirs._plain(path.stem), pouvoirs._plain(path.parent.name)
        score, why = 0.0, []
        missing = 0
        for word, variants in groups:
            if any(v in name for v in variants):
                score += 3
                why.append("nom")
            elif any(v in folder for v in variants):
                score += 1.5
                why.append("dossier")
            else:
                missing += 1
        if missing and (suffix in TEXT_SUFFIXES or suffix in ZIP_TEXT or suffix == ".pdf") \
                and time.monotonic() < read_budget:
            text = pouvoirs._plain(_read_text(path))
            for word, variants in groups:
                if any(v in name or v in folder for v in variants):
                    continue
                if any(re.search(r"\b" + re.escape(v), text) for v in variants):
                    score += 2
                    missing -= 1
                    why.append("contenu")
        if groups and missing == len(groups):
            continue                      # aucun mot trouvé nulle part
        score -= missing * 2              # un mot manquant compte contre
        results.append((path, mtime, score, why))
    results.sort(key=lambda item: (item[2], item[1]), reverse=True)
    return [(p, m, ", ".join(dict.fromkeys(w)) or "date et genre") for p, m, _s, w in results[:limit]]


def answer(text: str, roots: list[Path], today: date | None = None) -> tuple[str, int]:
    demande = parse(text, today)
    if not demande.words and not demande.kind and not demande.start:
        return "Dis-moi quoi chercher, par exemple : « la photo du camion de l'hiver passé » ou « mon CV ».", 0
    found = search(demande, roots)
    if not found:
        return f"Je n'ai rien trouvé ({demande.describe()}) dans tes dossiers personnels.", 0
    lines = [f"{len(found)} fichier(s) — {demande.describe()} :"]
    for path, mtime, why in found:
        when = datetime.fromtimestamp(mtime).strftime("%d/%m/%Y")
        lines.append(f"   {path.name}  ·  {when}  ·  {path.parent}  ({why})")
    if demande.kind == "image" and demande.words and all("date" in w for *_x, w in found):
        lines.append("Les photos se retrouvent par leur date et leur nom ; reconnaître ce qu'il y a dedans viendra plus tard.")
    return "\n".join(lines), len(found)
