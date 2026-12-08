# Service système, permissions et journal

Le terminal et l’interface graphique ne créent plus de `SystemService` local. Ils démarrent un processus `ios-ia-service` et communiquent avec lui en JSON Lines (`JSONL`, un objet JSON par ligne) sur son entrée et sa sortie standard.

```text
Terminal ou interface ──► Agent IA ──► ServiceClient JSONL ──► ios-ia-service
                                                              ├─ Permissions
                                                              ├─ Courtier d’actions
                                                              └─ Journal signé
```

L’orchestrateur IA ne possède ni `ActionBroker` ni `SystemService`. Il transmet seulement une intention structurée. Le processus système vérifie la permission, valide les arguments, journalise la décision et est le seul à pouvoir exécuter l’action par cette voie.

## Service autonome JSONL

Le paquet installe la commande suivante :

```bash
ios-ia-service --root . --journal :memory:
```

Le client utilisé par le terminal et l’interface lance le même module avec le Python courant, sans shell. Le service ne charge ni Claude, ni Ollama, ni le moteur de règles.

Demande simple, toujours acceptée par le protocole initial :

```json
{"action":"show_settings","arguments":{}}
```

Réponse :

```json
{"ok":true,"message":"...","data":{"provider":"service","status":"reussie"},"warning":null}
```

Les clients actuels ajoutent un identifiant et une opération. Les opérations de lecture sont `state`, `recent_actions`, `permissions` et `verify_journal` ; `dispatch` transmet une action.

## Confirmation entre processus

Un drapeau `confirmed: true` envoyé avec l’action n’a **aucun effet**. Pour une action sensible réelle :

1. le client envoie `dispatch` avec `can_confirm: true` ;
2. le service valide l’action à blanc, puis émet `confirmation_required` avec le même identifiant ;
3. le terminal ou la fenêtre demande à l’utilisateur ;
4. le client renvoie `confirmed: true` ou `false` dans un message `confirmation` ;
5. le service exécute seulement après un `true` explicite, sinon il annule.

Sans possibilité de confirmation, le résultat reste `confirmation_requise`. Une réponse invalide, absente ou arrivant avec le mauvais identifiant vaut refus.

## Permissions dans un fichier JSON

Au premier démarrage, le service crée `permissions.json` avec la politique actuelle :

- Linux : `$XDG_CONFIG_HOME/ios-ia/permissions.json`, ou `~/.config/ios-ia/permissions.json` ;
- Windows : `%APPDATA%\ios-ia\permissions.json`.

Il est possible de respecter un autre dossier de configuration avec `IOS_IA_CONFIG_DIR`, ou de choisir directement le fichier :

```bash
ios-ia --permissions /chemin/permissions.json
ios-ia-gui --permissions /chemin/permissions.json
```

La variable `IOS_IA_PERMISSIONS` offre le même choix. Contenu initial :

```json
{
  "respond": "allow",
  "list_files": "allow",
  "show_settings": "allow",
  "open_application": "confirm",
  "set_theme": "allow",
  "set_wallpaper": "confirm"
}
```

Les trois valeurs sont :

| Valeur | Effet |
| --- | --- |
| `allow` | Autoriser, tout en gardant les validations du courtier |
| `confirm` | Exiger une confirmation humaine pour une action réelle |
| `deny` | Refuser et journaliser la décision |

**Une action absente du fichier est refusée.** Le contenu d’un fichier existant n’est jamais fusionné avec les valeurs par défaut. Un JSON illisible ou une permission inconnue empêche le service de démarrer, au lieu de retomber sur une politique plus permissive. Recharge le terminal ou l’interface après une modification.

Sans `--execute`, `open_application` et `set_wallpaper` restent simulées même si leur permission est `allow` ou `confirm`.

## Applications autorisées par système

L’IA fournit uniquement un nom exact, présent dans la liste du système. Aucun chemin, argument, option, URL ou nom de fichier à ouvrir n’est accepté. Le courtier lance toujours une liste contenant seulement l’exécutable résolu, jamais une commande shell.

| Système | Noms acceptés |
| --- | --- |
| Linux | `firefox`, `code`, `gedit`, `kate` |
| Windows | `notepad`, `explorer`, `edge`, `code`, `firefox` |
| Autre | Aucun par défaut |

Une application autorisée mais introuvable produit une erreur sans lancer autre chose. `powershell`, `cmd.exe`, `bash`, les chemins comme `C:\Windows\notepad.exe` et les arguments comme `{"name":"notepad","args":[]}` sont refusés.

## Journal des actions

Par défaut, les actions sont enregistrées dans :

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

Chaque ligne contient un identifiant, la date UTC, l’action, ses arguments filtrés, la décision, le statut et le cerveau utilisé. Les réponses conversationnelles et le contenu des messages ne sont pas enregistrés.

Chaque événement est lié au précédent par une empreinte SHA-256. `verify_journal` contrôle cette chaîne et le terminal affiche le résultat avec `/journal`. Lorsque le fichier atteint `max_bytes`, il est renommé en `actions.1.jsonl` et les événements suivants sont écrits dans un nouveau fichier. Sur les systèmes qui le permettent, le fichier reçoit des permissions limitées à l’utilisateur (`0600`).

Dans le terminal :

- `/journal` affiche les dix dernières actions et vérifie la chaîne du journal fichier ;
- `/permissions` affiche la politique chargée par le processus système.

Ce mécanisme détecte les modifications dans le fichier courant ; il ne constitue pas encore un journal d’audit inviolable contre un administrateur ou un attaquant qui remplacerait toute la chaîne.
