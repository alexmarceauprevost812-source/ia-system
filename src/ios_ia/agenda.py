# SPDX-License-Identifier: MIT
# Repris de lexos-gamer (linux/events.py + agenda.py), © 2026 Alex Marceau Prevost, licence MIT.
"""Agenda LexOS, branché dans ios-ia : le MÊME fichier que LexOS Gamer.

Les événements sont rangés dans ~/.local/share/lexos-gaming/agenda.json : ce que
tu ajoutes dans LexOS Gamer apparaît dans ios-ia, et l'inverse.
"""
import calendar

JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
JOURS_COURTS = ("lun", "mar", "mer", "jeu", "ven", "sam", "dim")
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre")


def date_longue(jour):
    numero = "1er" if jour.day == 1 else str(jour.day)
    return f"{JOURS[jour.weekday()]} {numero} {MOIS[jour.month - 1]} {jour.year}"


def titre_mois(annee, mois):
    return f"{MOIS[mois - 1]} {annee}"


def semaines(annee, mois):
    """Semaines du mois, du lundi au dimanche ; 0 pour les cases hors du mois."""
    return calendar.Calendar(firstweekday=0).monthdayscalendar(annee, mois)


def mois_voisin(annee, mois, delta):
    index = annee * 12 + (mois - 1) + delta
    return index // 12, index % 12 + 1

from datetime import date, datetime, timedelta
import json
import math
import os
from pathlib import Path
import shutil
import struct
import subprocess
import uuid
import wave

REMINDERS = ((15, '15 min'), (30, '30 min'), (60, '1 h'), (120, '2 h'))
LATE_GRACE = timedelta(minutes=10)   # ordinateur en veille : un rappel manqué de peu sonne encore


def data_file():
    base = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    return base / 'lexos-gaming/agenda.json'


def load():
    try:
        data = json.loads(data_file().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    return [item for item in data if isinstance(item, dict) and item.get('date') and item.get('title')] \
        if isinstance(data, list) else []


def save(items):
    path = data_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def parse_time(text):
    """« 14:30 », « 14h30 », « 14 h 30 », « 9 h », « 9 », « 2:30 pm », « midi » -> « HH:MM ».

    ValueError (avec un message clair) sinon."""
    cleaned = text.strip().lower().replace(' ', '').replace('.', ':')
    if not cleaned:
        raise ValueError('heure vide')
    special = {'midi': '12:00', 'minuit': '00:00'}
    if cleaned in special:
        return special[cleaned]
    suffix = ''
    for end in ('am', 'pm', 'a:m:', 'p:m:'):
        if cleaned.endswith(end):
            suffix, cleaned = end[0], cleaned[:-len(end)]
            break
    cleaned = cleaned.replace('h', ':').rstrip(':')
    hours, _, minutes = cleaned.partition(':')
    if not hours.isdigit() or (minutes and not minutes.isdigit()):
        raise ValueError(f'Heure pas comprise : « {text.strip()} ». Ex. : 14h30, 9 h, 2:30 pm')
    hour, minute = int(hours), int(minutes or 0)
    if suffix:
        if not 1 <= hour <= 12:
            raise ValueError(f'Heure pas comprise : « {text.strip()} ».')
        hour = hour % 12 + (12 if suffix == 'p' else 0)
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise ValueError(f'Heure pas comprise : « {text.strip()} ». Ex. : 14h30, 9 h, 2:30 pm')
    return f'{hour:02d}:{minute:02d}'


def add(day, time_text, title, reminders, done=None):
    """Ajoute un événement (n'importe quel jour, passé compris) ; retourne-le.
    Heure vide = toute la journée (pas de rappel possible)."""
    title = title.strip()
    if not title:
        raise ValueError('Donnez un nom à l’événement.')
    time = parse_time(time_text) if time_text.strip() else ''
    item = {'id': uuid.uuid4().hex[:12], 'date': day.isoformat(), 'time': time, 'title': title,
            'reminders': sorted({int(minutes) for minutes in reminders}) if time else [], 'notified': [],
            'done': done}
    items = load()
    items.append(item)
    save(items)
    return item


def parse_day(text, default):
    """« 20/11 », « 20/11/2026 », « 2026-11-20 » -> date ; vide -> default ; ValueError sinon."""
    text = text.strip()
    if not text:
        return default
    if '-' in text:
        return date.fromisoformat(text)
    parts = [int(part) for part in text.replace('.', '/').split('/') if part]
    if len(parts) == 2:
        parts.append(default.year)
    day_number, month, year = parts
    return date(year if year > 99 else 2000 + year, month, day_number)


def update(event_id, day, time_text, title, reminders):
    """Modifie un événement (jour, heure, nom, rappels) ; garde son statut fait / pas fait.
    Les rappels sont réarmés si l'heure ou le jour change."""
    title = title.strip()
    if not title:
        raise ValueError('Donnez un nom à l’événement.')
    time = parse_time(time_text) if time_text.strip() else ''
    items = load()
    for item in items:
        if item.get('id') == event_id:
            moved = (item['date'], item.get('time', '')) != (day.isoformat(), time)
            item.update(date=day.isoformat(), time=time, title=title,
                        reminders=sorted({int(minutes) for minutes in reminders}) if time else [])
            if moved:
                item['notified'] = []
            save(items)
            return item
    raise ValueError('Cet événement n’existe plus.')


STATUSES = (None, True, False)          # à faire -> fait -> pas fait -> à faire


def status_label(done):
    return {None: 'À faire', True: 'Fait ✓', False: 'Pas fait'}[done]


def cycle_done(event_id):
    """Clic sur le statut : à faire -> fait -> pas fait -> à faire. Retourne le nouveau statut."""
    items = load()
    for item in items:
        if item.get('id') == event_id:
            current = item.get('done')
            item['done'] = STATUSES[(STATUSES.index(current) + 1) % 3] if current in STATUSES else True
            save(items)
            return item['done']
    return None


def remove(event_id):
    save([item for item in load() if item.get('id') != event_id])


def on_day(day):
    return sorted((item for item in load() if item['date'] == day.isoformat()),
                  key=lambda item: item.get('time') or '')


def days_with_events(year, month):
    prefix = f'{year:04d}-{month:02d}-'
    return {int(item['date'][8:10]) for item in load() if item['date'].startswith(prefix)}


def start_of(item):
    return datetime.fromisoformat(f"{item['date']}T{item.get('time') or '00:00'}")


def due(now=None):
    """Rappels à annoncer maintenant : [(événement, minutes)]. Les marque comme annoncés."""
    now = now or datetime.now()
    items, found, changed = load(), [], False
    for item in items:
        if not item.get('time'):
            continue
        start = start_of(item)
        for minutes in item.get('reminders', []):
            moment = start - timedelta(minutes=minutes)
            if minutes in item.get('notified', []) or now < moment:
                continue
            if now < start and now - moment <= LATE_GRACE:   # à l'heure (ou presque, après une veille)
                found.append((item, minutes))
            item.setdefault('notified', []).append(minutes)  # annoncé, ou trop tard : plus jamais
            changed = True
    if changed:
        save(items)
    return found


def label(minutes):
    return dict(REMINDERS).get(minutes, f'{minutes} min')


# --- « Ding » ---------------------------------------------------------------------------------

def ding_file():
    base = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    path = base / 'lexos-gaming/ding.wav'
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        rate, length = 44100, 1.2
        frames = bytearray()
        for index in range(int(rate * length)):
            t = index / rate
            # deux notes de cloche (mi puis do#) qui s'éteignent doucement
            tone = sum(math.sin(2 * math.pi * freq * t) * math.exp(-decay * t) * level
                       for freq, decay, level in ((1318.5, 3.2, 0.55), (2637.0, 5.0, 0.2), (1108.7, 2.4, 0.35)))
            frames += struct.pack('<h', int(max(-1.0, min(1.0, tone * 0.6)) * 32767))
        with wave.open(str(path), 'wb') as sound:
            sound.setnchannels(1)
            sound.setsampwidth(2)
            sound.setframerate(rate)
            sound.writeframes(bytes(frames))
    return path


def ding():
    """Joue le « ding » (PipeWire, PulseAudio ou ALSA) sans bloquer."""
    try:
        path = ding_file()
    except OSError:
        return False
    for player in ('pw-play', 'paplay', 'aplay'):
        if shutil.which(player):
            try:
                subprocess.Popen([player, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return True
            except OSError:
                continue
    return False


def today():
    return date.today()


def format_day(day):
    """Texte lisible des événements d'un jour, pour la conversation."""
    items = on_day(day)
    if not items:
        return f"Rien à l'agenda pour {date_longue(day)}."
    lines = [f"Agenda — {date_longue(day)} :"]
    for item in items:
        heure = item.get("time") or "toute la journée"
        statut = {True: " ✓ fait", False: " ✗ pas fait"}.get(item.get("done"), "")
        lines.append(f"• {heure} — {item['title']}{statut}")
    return "\n".join(lines)
