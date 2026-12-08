#!/usr/bin/env python3
"""Répare le dock du bureau LexOS (Moteur) dans un Portail installé avec une ancienne version.

Deux corrections, les mêmes que dans LexOS 2.0 (8 déc. 2026) :
  1. bureau/applis.py : le dock lance l'application par sa ligne Exec= et VÉRIFIE
     qu'elle s'ouvre (dans le Portail, « gio launch » échouait sans rien dire).
  2. settings.py : « Dock à droite / en bas » déplace aussi le dock du bureau,
     plus seulement Plank (qui ne tourne pas dans le Portail).

Une copie de chaque fichier est gardée (.avant-reparation). Rien n'est touché si le
code attendu n'est pas trouvé. Usage : sudo python3 ~/ios-ia/outils/reparer-dock-lexos.py
Annuler : sudo python3 ~/ios-ia/outils/reparer-dock-lexos.py --annuler
"""
import re
import shutil
import sys
from pathlib import Path

RACINE = Path(sys.argv[sys.argv.index("--racine") + 1]) if "--racine" in sys.argv else Path("/usr/lib/lexos")
APPLIS = RACINE / "bureau" / "applis.py"
SETTINGS = RACINE / "settings.py"
MARQUE = "# ios-ia : réparation du dock (8 déc. 2026)"

AIDES_APPLIS = '''
''' + MARQUE + '''
def _exec_du_desktop(chemin):
    import configparser, shlex, shutil as _sh
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.optionxform = str
    try:
        cp.read(chemin, encoding="utf-8")
        e = cp["Desktop Entry"]
        argv = [a for a in shlex.split(e.get("Exec", "")) if not (len(a) == 2 and a.startswith("%"))]
    except Exception:
        return []
    if not argv or not (_sh.which(argv[0]) or Path(argv[0]).is_file()):
        return []
    if e.get("Terminal", "").lower() == "true":
        for terminal, option in (("lexos-pro-terminal", "-e"), ("xfce4-terminal", "-x"),
                                 ("x-terminal-emulator", "-e")):
            if _sh.which(terminal):
                return [terminal, option] + argv
    return argv


def _parti(cmd, attente=1.2):
    import subprocess as _sp
    try:
        proc = _sp.Popen(cmd, stdin=_sp.DEVNULL, stdout=_sp.DEVNULL, stderr=_sp.DEVNULL,
                         start_new_session=True, cwd=str(Path.home()))
    except OSError:
        return False
    try:
        return proc.wait(timeout=attente) == 0
    except _sp.TimeoutExpired:
        return True


def _lancer_desktop(cible):
    import shutil as _sh
    essais = []
    direct = _exec_du_desktop(cible)
    if direct:
        essais.append(direct)
    if _sh.which("gio"):
        essais.append(["gio", "launch", cible])
    if _sh.which("exo-open"):
        essais.append(["exo-open", cible])
    if _sh.which("gtk-launch"):
        essais.append(["gtk-launch", Path(cible).name])
    return any(_parti(cmd) for cmd in essais)


'''

ACT_DOCK = '''def act_dock(arg):
    ''' + MARQUE + '''
    import subprocess as _sp
    if arg not in DOCKS:
        return {"ok": False, "erreur": "position : droite|gauche|bas|haut"}
    bureau = None
    if arg in ("droite", "bas"):
        try:
            _ios_ia_reglages_bureau().ecrire({"demon_dock_cote": arg})
            bureau = True
        except Exception:
            bureau = False
    try:
        plank_roule = _sp.run(["pgrep", "-x", "plank"], capture_output=True, timeout=3).returncode == 0
    except Exception:
        plank_roule = False
    plank = _run(["lexos", "dock", arg]) if plank_roule else None
    if bureau or (plank and plank.get("ok")):
        return {"ok": True}
    if plank:
        return plank
    if arg in ("gauche", "haut"):
        return {"ok": False, "erreur": "Le dock du bureau LexOS se place à droite ou en bas."}
    return {"ok": False, "erreur": "Le dock du bureau n'a pas pu être déplacé."}


def _ios_ia_reglages_bureau():
    dossier = str(Path(__file__).resolve().parent / "bureau")
    if dossier not in sys.path:
        sys.path.insert(0, dossier)
    import reglages
    return reglages
'''

ETAT_DOCK = '''
    ''' + MARQUE + '''
    try:
        import subprocess as _sp
        if _sp.run(["pgrep", "-x", "plank"], capture_output=True, timeout=3).returncode != 0:
            return _ios_ia_reglages_bureau().lire().get("demon_dock_cote")
    except Exception:
        pass
'''


def sauver(fichier: Path) -> None:
    copie = fichier.with_name(fichier.name + ".avant-reparation")
    if not copie.exists():
        shutil.copy2(fichier, copie)


def reparer_applis() -> str:
    texte = APPLIS.read_text(encoding="utf-8")
    if MARQUE in texte or "_lancer_desktop(" in texte:
        return "déjà réparé"
    bloc = re.search(r'(    if genre == "desktop":\n)((?:        .*\n|\s*\n)+?)(?=    if |    return |\Z)', texte)
    if not bloc or "def lancer(" not in texte:
        return "ÉCHEC : code du lanceur introuvable (version trop différente) — rien n'a été changé"
    texte = texte[:bloc.start(2)] + "        return _lancer_desktop(cible)\n" + texte[bloc.end(2):]
    texte = texte.replace("def lancer(", AIDES_APPLIS.lstrip("\n") + "def lancer(", 1)
    if "from pathlib import Path" not in texte:
        texte = "from pathlib import Path\n" + texte
    compile(texte, str(APPLIS), "exec")
    sauver(APPLIS)
    APPLIS.write_text(texte, encoding="utf-8")
    return "réparé"


def reparer_settings() -> str:
    texte = SETTINGS.read_text(encoding="utf-8")
    if MARQUE in texte or "demon_dock_cote" in texte:
        return "déjà réparé"
    bloc = re.search(r"def act_dock\(arg\):\n(?:    .*\n|\s*\n)+?(?=\S)", texte)
    if not bloc:
        return "ÉCHEC : réglage du dock introuvable — rien n'a été changé"
    texte = texte[:bloc.start()] + ACT_DOCK + "\n\n" + texte[bloc.end():]
    etat = re.search(r'def _dock_etat\(\):\n(    """[\s\S]*?"""\n)?', texte)
    if etat:
        texte = texte[:etat.end()] + ETAT_DOCK + texte[etat.end():]
    for besoin in ("import sys", "from pathlib import Path"):
        if besoin not in texte:
            texte = besoin + "\n" + texte
    compile(texte, str(SETTINGS), "exec")
    sauver(SETTINGS)
    SETTINGS.write_text(texte, encoding="utf-8")
    return "réparé"


def annuler() -> None:
    for fichier in (APPLIS, SETTINGS):
        copie = fichier.with_name(fichier.name + ".avant-reparation")
        if copie.exists():
            shutil.copy2(copie, fichier)
            print(f"  ↺ {fichier} remis comme avant")


def main() -> int:
    if "--annuler" in sys.argv:
        annuler()
        return 0
    manque = [str(f) for f in (APPLIS, SETTINGS) if not f.is_file()]
    if manque:
        print("Fichiers LexOS introuvables : " + ", ".join(manque))
        print("Le bureau LexOS moteur n'est peut-être pas installé à cet endroit dans ce Portail.")
        return 1
    try:
        resultats = {"Dock qui ouvre les applis (bureau/applis.py)": reparer_applis(),
                     "Dock à droite dans les Paramètres (settings.py)": reparer_settings()}
    except PermissionError:
        print("Il faut les droits d'administration : relance avec sudo.")
        return 1
    except SyntaxError as exc:
        print(f"Réparation abandonnée, rien n'a été écrit : {exc}")
        return 1
    for nom, etat in resultats.items():
        print(f"  {'✓' if 'ÉCHEC' not in etat else '✗'} {nom} : {etat}")
    print("\nFerme le Portail (dans Windows : wsl --shutdown) puis rouvre-le avec Ctrl+Alt+L.")
    return 0 if all("ÉCHEC" not in e for e in resultats.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
