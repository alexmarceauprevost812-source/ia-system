"""Permissions accordées aux actions proposées par les cerveaux IA."""

from __future__ import annotations

from enum import Enum
import json
from pathlib import Path

from .apparence import default_config_dir


class Permission(str, Enum):
    """Niveau d'autorisation d'une action système."""

    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


DEFAULT_PERMISSIONS = {
    "respond": Permission.ALLOW,
    "list_files": Permission.ALLOW,
    "show_settings": Permission.ALLOW,
    "open_application": Permission.CONFIRM,
    # Le thème ne touche que la configuration d'ios-ia : autorisé.
    "set_theme": Permission.ALLOW,
    # Le fond d'écran modifie le bureau : confirmation obligatoire.
    "set_wallpaper": Permission.CONFIRM,
    # Diagnostic de l'ordi : lecture seulement.
    "system_status": Permission.ALLOW,
    # Rangement des téléchargements et son annulation : déplacent des fichiers.
    "organize_downloads": Permission.CONFIRM,
    "undo_organize": Permission.CONFIRM,
    # Recherche et gros fichiers : lecture seulement, résultats à l'utilisateur.
    "find_files": Permission.ALLOW,
    "biggest_files": Permission.ALLOW,
    # Ouvrir un dossier personnel connu : confirmation, comme une application.
    "open_folder": Permission.CONFIRM,
    # LexOS : luminosité (10 à 100 %) et capture d'écran, sans danger et réversibles.
    "lexos_luminosite": Permission.ALLOW,
    "lexos_capture": Permission.ALLOW,
    # Mon espace et Connexions : toujours avec ta permission.
    "open_espace": Permission.CONFIRM,
    "use_connexion": Permission.CONFIRM,
    # Agenda (le même que LexOS Gamer) : lire sans demander, écrire avec ta permission.
    "agenda_list": Permission.ALLOW,
    "agenda_add": Permission.CONFIRM,
    # Routines : toute la liste est montrée, une seule permission pour le groupe.
    "run_routine": Permission.CONFIRM,
    # Le mode magique (Claude propose une vraie commande) : DÉSACTIVÉ par défaut.
    # On l'active dans les Réglages ; même activé, chaque commande est confirmée.
    "run_command": Permission.DENY,
}

# Actions qui touchent au système : simulées tant que --execute n'est pas activé.
SIDE_EFFECT_ACTIONS = frozenset(
    {"open_application", "set_wallpaper", "organize_downloads", "undo_organize", "open_folder",
     "lexos_luminosite", "lexos_capture", "open_espace", "use_connexion", "agenda_add", "run_command", "run_plan", "undo_magic", "look_screen"}
)


def default_permissions_path() -> Path:
    """Emplacement lisible de la politique, sans dépendre du dossier courant."""

    return default_config_dir() / "permissions.json"


def _defaults_as_json() -> dict[str, str]:
    return {action: permission.value for action, permission in DEFAULT_PERMISSIONS.items()}


class PermissionPolicy:
    """Politique restrictive : toute action absente est toujours refusée."""

    def __init__(
        self,
        overrides: dict[str, Permission | str] | None = None,
        *,
        include_defaults: bool = True,
        path: Path | str | None = None,
    ) -> None:
        self.path = Path(path).expanduser() if path is not None else None
        self._permissions = dict(DEFAULT_PERMISSIONS) if include_defaults else {}
        for action, permission in (overrides or {}).items():
            self._permissions[action] = Permission(permission)

    @classmethod
    def from_file(cls, path: Path | str | None = None) -> "PermissionPolicy":
        """Charge le JSON utilisateur, ou crée le fichier de politique par défaut.

        Un fichier existant n'est jamais fusionné avec les valeurs par défaut :
        retirer une action du fichier la rend donc refusée, comme attendu.
        """

        policy_path = Path(path).expanduser() if path is not None else default_permissions_path()
        if not policy_path.exists():
            cls._write_default(policy_path)
        try:
            data = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Permissions illisibles dans {policy_path} : {exc}") from exc
        if not isinstance(data, dict):
            raise ValueError(f"Permissions invalides dans {policy_path} : un objet JSON est requis.")
        loaded: dict[str, Permission] = {}
        for action, permission in data.items():
            if not isinstance(action, str) or not action or action != action.strip():
                raise ValueError(f"Nom d'action invalide dans {policy_path}.")
            try:
                loaded[action] = Permission(permission)
            except ValueError as exc:
                choices = ", ".join(item.value for item in Permission)
                raise ValueError(
                    f"Permission invalide pour {action!r} dans {policy_path}. "
                    f"Valeurs acceptées : {choices}."
                ) from exc
        # include_defaults=False est essentiel : une omission vaut refus.
        return cls(loaded, include_defaults=False, path=policy_path)

    @staticmethod
    def _write_default(path: Path) -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("x", encoding="utf-8", newline="\n") as stream:
                json.dump(_defaults_as_json(), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
            try:
                path.chmod(0o600)
            except OSError:
                pass
        except FileExistsError:
            # Un autre service vient de créer le fichier : il sera relu.
            pass
        except OSError as exc:
            raise ValueError(f"Impossible de créer {path} : {exc}") from exc

    def missing_defaults(self) -> list[str]:
        """Actions connues d'ios-ia absentes du fichier (donc refusées)."""

        return sorted(action for action in DEFAULT_PERMISSIONS if action not in self._permissions)

    @classmethod
    def add_missing_defaults(cls, path: Path | str | None = None) -> list[str]:
        """Ajoute au fichier les nouvelles actions, avec leur permission par défaut.

        Les réglages déjà présents ne sont jamais modifiés. À lancer seulement
        à la demande de l'utilisateur (ios-ia --maj-permissions).
        """

        policy = cls.from_file(path)
        missing = policy.missing_defaults()
        if not missing or policy.path is None:
            return []
        data = json.loads(policy.path.read_text(encoding="utf-8"))
        for action in missing:
            data[action] = DEFAULT_PERMISSIONS[action].value
        policy.path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return missing

    def reload_if_changed(self) -> None:
        """Relit le fichier s'il a changé (ex. le mode magique activé dans les Réglages)."""
        if self.path is None:
            return
        try:
            stamp = self.path.stat().st_mtime_ns
        except OSError:
            return
        if stamp != getattr(self, "_stamp", None):
            if getattr(self, "_stamp", None) is not None:
                try:
                    self._permissions = PermissionPolicy.from_file(self.path)._permissions
                except ValueError:
                    return
            self._stamp = stamp

    @classmethod
    def set_permission(cls, action: str, permission: str, path: Path | str | None = None) -> Path:
        """Change UNE permission dans le fichier (ex. activer le mode magique)."""
        policy = cls.from_file(path)
        data = json.loads(policy.path.read_text(encoding="utf-8"))
        data[action] = Permission(permission).value
        policy.path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return policy.path

    def for_action(self, action: str) -> Permission:
        return self._permissions.get(action, Permission.DENY)

    def as_dict(self) -> dict[str, str]:
        return {
            action: permission.value
            for action, permission in sorted(self._permissions.items())
        }
