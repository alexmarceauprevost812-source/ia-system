"""Client JSONL du processus système ios-ia-service.

Ce module ne contient ni courtier d'actions ni politique : il ne sait que
transmettre des intentions et relayer les demandes de confirmation humaine.
"""

from __future__ import annotations

import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any

from .models import ActionRequest, ActionResult


class ServiceError(RuntimeError):
    """Erreur de communication avec le processus système."""


class ServiceClient:
    """Dialogue avec un vrai processus ``ios-ia-service`` sur stdin/stdout."""

    def __init__(
        self,
        root: Path | str | None = None,
        execute: bool = False,
        journal: str | Path | None = None,
        permissions: str | Path | None = None,
        provider: str = "service",
        model: str | None = None,
        command: list[str] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._ids = itertools.count(1)
        self._closed = False
        if command:
            command = list(command)
        elif getattr(sys, "frozen", False):
            # Version .exe (PyInstaller) : le .exe se relance lui-même en mode service.
            from .service_cli import EMBEDDED_SERVICE_FLAG

            command = [sys.executable, EMBEDDED_SERVICE_FLAG]
        else:
            command = [sys.executable, "-m", "ios_ia.service_cli"]
        command.extend(["--root", str(root or Path.cwd()), "--provider", provider])
        if model is not None:
            command.extend(["--model", model])
        if execute:
            command.append("--execute")
        if journal is not None:
            command.extend(["--journal", str(journal)])
        if permissions is not None:
            command.extend(["--permissions", str(permissions)])
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self._process = subprocess.Popen(  # noqa: S603 - commande construite localement
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=creationflags,
                env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"},
            )
        except OSError as exc:
            raise ServiceError(f"Impossible de démarrer ios-ia-service : {exc}") from exc
        try:
            self.state()
        except Exception:
            self.close()
            raise

    def __enter__(self) -> "ServiceClient":
        return self

    def __exit__(self, *_args) -> None:
        self.close()

    @property
    def pid(self) -> int:
        return self._process.pid

    def _write(self, payload: dict[str, Any]) -> None:
        if self._closed or self._process.stdin is None:
            raise ServiceError("Le service système est fermé.")
        line = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
        try:
            self._process.stdin.write(line)
            self._process.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise ServiceError("Le service système ne répond plus.") from exc

    def _read(self) -> dict[str, Any]:
        if self._process.stdout is None:
            raise ServiceError("La sortie du service système est indisponible.")
        line = self._process.stdout.readline()
        if not line:
            details = ""
            try:
                self._process.wait(timeout=2)
                if self._process.stderr is not None:
                    details = self._process.stderr.read().strip()
            except (subprocess.TimeoutExpired, OSError):
                pass
            suffix = f" {details}" if details else ""
            raise ServiceError(f"Le service système s'est arrêté.{suffix}")
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ServiceError("Réponse JSONL invalide du service système.") from exc
        if not isinstance(message, dict):
            raise ServiceError("Réponse invalide du service système.")
        return message

    @staticmethod
    def _decode_result(payload: Any) -> ActionResult:
        if not isinstance(payload, dict):
            raise ServiceError("Résultat invalide du service système.")
        data = payload.get("data", {})
        if not isinstance(data, dict):
            raise ServiceError("Données invalides du service système.")
        return ActionResult(
            bool(payload.get("ok")),
            str(payload.get("message", "")),
            data,
            payload.get("warning") if isinstance(payload.get("warning"), str) else None,
        )

    def _rpc(
        self,
        operation: str,
        confirm=None,
        **payload: Any,
    ) -> ActionResult:
        with self._lock:
            request_id = next(self._ids)
            self._write({"id": request_id, "operation": operation, **payload})
            while True:
                message = self._read()
                if message.get("id") != request_id:
                    raise ServiceError("Identifiant de réponse inattendu du service système.")
                kind = message.get("type")
                if kind == "confirmation_required":
                    action = message.get("action")
                    arguments = message.get("arguments", {})
                    granted = False
                    if isinstance(action, str) and isinstance(arguments, dict) and confirm:
                        try:
                            granted = confirm(ActionRequest(action, arguments)) is True
                        except Exception:
                            granted = False
                    self._write(
                        {"id": request_id, "type": "confirmation", "confirmed": granted}
                    )
                    continue
                if kind != "result":
                    raise ServiceError("Type de réponse inconnu du service système.")
                return self._decode_result(message.get("result"))

    def dispatch(
        self,
        request: ActionRequest,
        confirm=None,
        brain: str | None = None,
        untrusted: bool = False,
    ) -> ActionResult:
        return self._rpc(
            "dispatch",
            confirm=confirm,
            action=request.name,
            arguments=request.arguments,
            brain=brain or "inconnu",
            can_confirm=callable(confirm),
            untrusted=bool(untrusted),
        )

    def _data(self, operation: str, **payload: Any) -> dict[str, Any]:
        result = self._rpc(operation, **payload)
        if not result.ok:
            raise ServiceError(result.message)
        return result.data

    def state(self) -> dict[str, Any]:
        return self._data("state")

    def recent_actions(self, limit: int = 10) -> list[dict[str, Any]]:
        events = self._data("recent_actions", limit=limit).get("events", [])
        if not isinstance(events, list):
            raise ServiceError("Journal invalide reçu du service système.")
        return events

    def permissions(self) -> dict[str, str]:
        permissions = self._data("permissions").get("permissions", {})
        if not isinstance(permissions, dict):
            raise ServiceError("Politique invalide reçue du service système.")
        return permissions

    def verify_journal(self) -> tuple[bool, str] | None:
        data = self._data("verify_journal")
        if not data.get("available", True):
            return None
        return bool(data.get("intact")), str(data.get("explanation", ""))

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                if self._process.stdin is not None:
                    self._process.stdin.close()
                self._process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                self._process.terminate()
                try:
                    self._process.wait(timeout=2)
                except (OSError, subprocess.TimeoutExpired):
                    self._process.kill()
                    self._process.wait()
            finally:
                for stream in (self._process.stdout, self._process.stderr):
                    if stream is not None:
                        stream.close()
