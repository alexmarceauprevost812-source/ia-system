"""Prototype de l'agent système ios-ia."""

__version__ = "0.4.0"


# --- Windows : jamais de fenêtre noire qui clignote -------------------------
# Lancé avec pythonw (menu Démarrer, îlot), chaque petit programme appelé en
# arrière-plan (nvidia-smi pour la température, claude -p pour le cerveau…)
# ouvrait une console noire une fraction de seconde — toutes les 4 secondes
# pour la température. Tout ce qu'ios-ia lance est donc créé SANS console,
# sauf si l'appel demande lui-même autre chose. Une vraie application (Bloc-notes,
# Edge) garde sa fenêtre : seule la console est supprimée.
import os as _os

if _os.name == "nt":
    import subprocess as _subprocess

    _PopenOriginal = _subprocess.Popen

    class _PopenSansConsole(_PopenOriginal):  # type: ignore[misc, valid-type]
        def __init__(self, *args, **kwargs):
            if not kwargs.get("creationflags"):
                kwargs["creationflags"] = getattr(_subprocess, "CREATE_NO_WINDOW", 0x08000000)
            super().__init__(*args, **kwargs)

    _subprocess.Popen = _PopenSansConsole  # type: ignore[misc]
