"""Permissions accordées aux actions proposées par les cerveaux IA."""

from __future__ import annotations

from enum import Enum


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
}

# Actions qui touchent au système : simulées tant que --execute n'est pas activé.
SIDE_EFFECT_ACTIONS = frozenset({"open_application", "set_wallpaper"})


class PermissionPolicy:
    """Politique restrictive : toute action inconnue est refusée."""

    def __init__(self, overrides: dict[str, Permission | str] | None = None) -> None:
        self._permissions = dict(DEFAULT_PERMISSIONS)
        for action, permission in (overrides or {}).items():
            self._permissions[action] = Permission(permission)

    def for_action(self, action: str) -> Permission:
        return self._permissions.get(action, Permission.DENY)

    def as_dict(self) -> dict[str, str]:
        return {
            action: permission.value
            for action, permission in sorted(self._permissions.items())
        }
