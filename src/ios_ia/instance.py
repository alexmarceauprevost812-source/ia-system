"""Une seule fenêtre ios-ia : la barre du bureau LexOS lui passe ses questions.

La première fenêtre ouverte écoute sur un petit canal local (une « prise » Unix
dans le dossier de session, lisible par toi seul). Quand on écrit dans la barre du
bureau, `ios-ia-gui --question "…"` envoie la question à cette fenêtre au lieu d'en
ouvrir une deuxième. Rien ne sort de l'ordinateur.
"""
from __future__ import annotations

import json
import os
import socket
import tempfile
import threading
from pathlib import Path

MAX_BYTES = 8192


def socket_path() -> Path:
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    uid = os.getuid() if hasattr(os, "getuid") else "u"
    return Path(base) / f"ios-ia-{uid}.sock"


def send_question(question: str, path: Path | None = None) -> bool:
    """Envoie la question à la fenêtre déjà ouverte. False s'il n'y en a pas."""

    if not hasattr(socket, "AF_UNIX"):
        return False
    path = path or socket_path()
    if not path.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(2)
            client.connect(str(path))
            client.sendall(json.dumps({"question": question[:4000]}).encode("utf-8"))
        return True
    except OSError:
        return False


def listen(on_question, path: Path | None = None) -> bool:
    """Écoute les questions envoyées par la barre du bureau (dans un fil à part)."""

    if not hasattr(socket, "AF_UNIX"):
        return False
    path = path or socket_path()
    try:
        if path.exists():
            if send_question("", path):  # une autre fenêtre écoute déjà
                return False
            path.unlink()            # prise abandonnée par une fenêtre fermée
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old_umask = os.umask(0o177)  # prise lisible par toi seul
        try:
            server.bind(str(path))
        finally:
            os.umask(old_umask)
        server.listen(4)
    except OSError:
        return False

    def loop():
        while True:
            try:
                connection, _ = server.accept()
            except OSError:
                return
            with connection:
                try:
                    connection.settimeout(2)
                    data = connection.recv(MAX_BYTES)
                    question = json.loads(data.decode("utf-8")).get("question", "")
                except (OSError, ValueError, AttributeError):
                    continue
                if isinstance(question, str):
                    on_question(question.strip())

    threading.Thread(target=loop, daemon=True).start()
    return True
