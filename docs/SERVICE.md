# Service système, permissions et journal

La version 0.3 sépare les actions système de l’IA et du terminal. `SystemService` ne dépend d’aucun planificateur : Claude, Ollama, les règles hors ligne ou une future interface graphique passent par le même point d’entrée.

## Permissions par action

| Action | Permission par défaut | Sans `--execute` | Avec `--execute` |
| --- | --- | --- | --- |
| `respond` | Autorisée | Réponse affichée, non journalisée | Identique |
| `list_files` | Autorisée | Lecture limitée au dossier de travail | Identique |
| `show_settings` | Autorisée | Affichage des réglages non sensibles | Identique |
| `open_application` | Confirmation | Simulation | Confirmation humaine obligatoire |
| Action inconnue | Refusée | Refus journalisé | Refus journalisé |

La politique est définie dans `ios_ia.permissions.PermissionPolicy`. Une action absente de la politique est refusée par défaut. La liste des applications ouvrables reste également limitée par `ActionBroker`.

## Service autonome JSONL

Le paquet installe une commande séparée :

```bash
ios-ia-service --root . --journal :memory:
```

Elle lit un objet JSON par ligne sur l’entrée standard et répond sur la sortie standard. Elle ne lance ni Claude, ni Ollama, ni le terminal.

Exemple :

```json
{"action":"show_settings","arguments":{}}
```

Réponse :

```json
{"ok":true,"message":"...","data":{"provider":"service","status":"reussie"},"warning":null}
```

Le service autonome peut aussi fonctionner avec `--execute`. Une action sensible reçoit alors le statut `confirmation_requise`, car le transport JSONL initial ne contient pas encore de dialogue de confirmation. Le terminal interactif fournit cette confirmation au service intégré.

## Journal des actions

Par défaut, le terminal enregistre les actions dans :

- Linux : `$XDG_STATE_HOME/ios-ia/actions.jsonl`, ou `~/.local/state/ios-ia/actions.jsonl` ;
- Windows : `%LOCALAPPDATA%\ios-ia\actions.jsonl`.

L’emplacement peut être changé :

```bash
ios-ia --journal /chemin/actions.jsonl
```

Pour une session sans fichier persistant :

```bash
ios-ia --journal :memory:
```

Chaque ligne contient un identifiant, la date UTC, l’action, ses arguments filtrés, la décision, le statut et le cerveau utilisé. Les réponses conversationnelles et le contenu des messages ne sont pas enregistrés. Sur les systèmes qui le permettent, le fichier reçoit des permissions limitées à l’utilisateur (`0600`).

Dans le terminal :

- `/journal` affiche les dix dernières actions ;
- `/permissions` affiche la politique appliquée à chaque action.

Ce journal est un outil de transparence pour le prototype, pas encore un journal d’audit inviolable ou signé.
