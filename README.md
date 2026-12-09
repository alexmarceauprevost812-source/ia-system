<p align="center"><img src="docs/logo-ios-ia.png" alt="Logo ios-ia : un cerveau moitié orange (Claude), moitié bleu ciel (IA locale)" width="220"></p>

# ios-ia

**Un système d’exploitation open source pensé autour de l’intelligence artificielle locale.**

> **État actuel : prototype 0.4 en espace utilisateur.** Ce dépôt ne contient pas encore un système d’exploitation démarrable. Il comprend une interface graphique de bureau, un terminal IA, un cerveau hybride optionnel et un service système séparé avec permissions et journal.

## Vision

ios-ia vise à construire progressivement un environnement Linux où l’IA est une interface native du système : elle peut dialoguer avec l’utilisateur et demander des actions concrètes, sans recevoir un accès arbitraire à la machine.

Le projet est indépendant d’Apple et ne cherche pas à copier iOS. Il repose sur trois principes :

- **IA par défaut** : un modèle local via Ollama constitue le point d’entrée principal.
- **Local d’abord** : les données et les demandes restent sur la machine lorsque le modèle local est utilisé.
- **Pouvoir limité** : l’IA produit une intention structurée ; un courtier d’actions vérifie chaque demande avant son exécution.

## Fonctionnalités de la version 0.4

- Interface graphique PC noire et orange avec `ios-ia-gui`.
- Conversation IA sans blocage de la fenêtre et mémoire de session.
- Indicateur du cerveau actif : Claude en orange, Ollama en bleu ciel.
- Confirmation graphique des actions sensibles et journal visible.
- Fonds unis temporaires en attendant les images définitives.
- Processus système séparé `ios-ia-service`, utilisé obligatoirement par le terminal et l’interface via JSONL.
- Confirmation humaine relayée par le service : l’IA ne peut pas s’auto-accorder une action.
- Permissions lisibles dans `permissions.json`, avec refus de toute action absente.
- Applications autorisées par système, dont Notepad, Explorateur, Edge et Code sous Windows, sans chemin ni argument venant de l’IA.
- Journal JSONL consultable avec `/journal`, sans contenu des conversations.
- Politique visible avec `/permissions`.
- Terminal interactif guidé en orange, lancé avec la commande `ios-ia`.
- Conversation ou demande d’action en langage naturel avec Ollama.
- Contexte conservé pendant la session et effaçable avec `/nouveau`.
- Modèle configurable, `llama3.2:3b` par défaut.
- Actions système initiales : ouvrir une application autorisée, lister des fichiers et afficher la configuration.
- Simulation des ouvertures d’applications par défaut ; `--execute` est nécessaire pour une exécution réelle.
- Navigation limitée au dossier de travail.
- Commandes simples hors ligne comme solution de secours.
- Tests automatisés sans dépendance externe.

## Démos

**👁️ La vue** : Claude demande à voir l'écran, tu vois la capture exacte, tu tapes « oui », il décrit (accéléré 2×).

<p align="center"><img src="docs/demos/vue.gif" alt="Démo de la vue : capture montrée, signature oui, description de l'écran" width="820"></p>

**🖥️ Le bureau** : mode fenêtre (pouvoirs, journal des actions), puis mode bureau avec la pastille et les docks.

<p align="center"><img src="docs/demos/bureau.gif" alt="Démo du bureau ios-ia sous Windows" width="820"></p>

## Mode magique ✨ (Claude propose, tu décides)

Avec le cerveau **Claude**, ios-ia peut proposer une vraie commande quand aucun pouvoir connu ne suffit.
L'humain garde toujours le dernier mot :

- désactivé par défaut — Réglages › « Mode magique », ou `ios-ia --mode-magique oui` ;
- chaque commande est **montrée telle quelle** et ne s'exécute que si tu **tapes le mot « oui »** au complet (ta signature ; un clic ou « o » ne suffit pas) ;
- 🟢 regarde seulement · 🟠 modifie quelque chose → tape « oui » ;
- 🔴 dangereuse (effacer un fichier précis, fermer un programme, redémarrer…) → tape « OUI » en majuscules ;
- ⛔ interdite, même signée : sudo, disques, code caché ou téléchargé (`curl | sh`), secrets,
  effacer en masse (`~`, `/`, `*`, dossier courant) ;
- pour effacer, tu **retapes le nom** de ce qui sera effacé (copier-coller à la souris permis), et ça va à la corbeille ;
- **règle du trio mortel** : si la conversation contient du contenu pas fiable (texte collé, lien, fichier
  téléchargé), plus aucune commande réseau, et une modification demande « OUI » ;
- plans de 2 à 6 commandes signés une fois ; la pastille montre l'étape en cours et **■ ARRÊTER** coupe la commande ;
- au plus 10 commandes par minute ;
- **la cage** (LexOS / Linux / WSL2, avec `bubblewrap`) : la commande voit tout le système en lecture seule,
  écrit seulement dans le dossier visé et n'a pas Internet sauf si elle en a besoin ;
- **↩️ Annuler** : avant une modification, une copie de sécurité est faite ; « Annuler cette action »
  (ou dire « annule ») remet tout comme avant, et la version d'après va à la corbeille ;
- **👁️ la vue** : Claude peut demander à voir ton écran ; tu vois la capture exacte avant, tu tapes « oui »,
  elle part sans aucun outil et elle est effacée tout de suite ; la conversation devient « pas fiable » ;
- l'IA locale (Ollama) ne peut jamais proposer de commande : le service la refuse ;
- durée limitée (2 min), sortie limitée, chaque commande est inscrite au journal.

## Installer sur Windows en une commande

Pas besoin de changer de système : ios-ia s'ajoute à ton Windows. Ouvre
**PowerShell** et colle :

```powershell
irm https://raw.githubusercontent.com/alexmarceauprevost812-source/ia-system/main/install.ps1 | iex
```

Ça installe ios-ia dans ton compte (`%LOCALAPPDATA%\ios-ia`, sans droits
d'administrateur), l'ajoute au menu Démarrer, met **l'îlot** (la pastille ios-ia
en haut au centre) au démarrage de Windows et ajoute la commande `ios-ia`.
Python 3.11+ est nécessaire : s'il manque, l'installateur propose de l'installer
avec `winget`. Relancer la commande (ou `ios-ia-maj`) met à jour ;
`ios-ia-maj -Desinstaller` enlève tout. Lis le script avant de le lancer :
[install.ps1](install.ps1).

## Télécharger pour Windows (sans Python)

GitHub fabrique automatiquement trois programmes Windows à chaque mise à jour de `main` :

- `ios-ia.exe` : le terminal IA ;
- `ios-ia-bureau.exe` : l’interface graphique (cerveau hybride par défaut) ;
- `ios-ia-banc.exe` : le banc d’attaques en français.

Pour les obtenir : onglet **Actions** du dépôt → **Version Windows** → la dernière exécution réussie → **ios-ia-windows** (zip). Les versions officielles (étiquettes `v*`) apparaissent aussi dans **Releases**.

Claude Code et Ollama s’installent séparément ; sans eux, ios-ia fonctionne avec les règles hors ligne.

## Démarrage rapide

Prérequis : Python 3.11 ou plus récent, Git et [Ollama](https://ollama.com/).

```bash
git clone https://github.com/alexmarceauprevost812-source/ia-system.git
cd ios-ia
python -m pip install -e .
ollama pull llama3.2:3b
```

Démarre Ollama dans un autre terminal s’il ne fonctionne pas déjà :

```bash
ollama serve
```

Puis lance l’interface graphique :

```bash
ios-ia-gui
```

Ou le terminal interactif :

```bash
ios-ia
```

Tu peux parler naturellement ou utiliser `/aide` pour découvrir les commandes. Il est aussi possible d’envoyer une demande unique :

```bash
ios-ia "Bonjour, que peux-tu faire ?"
ios-ia "Ouvre Firefox"
ios-ia "Liste les fichiers du dossier courant"
```

Le terminal interactif et les demandes uniques avec `--execute` demandent une confirmation avant chaque ouverture. Pour une demande unique :

```bash
ios-ia --execute "Ouvre Firefox"
```

Sans Ollama, le moteur de secours reconnaît quelques commandes simples :

```bash
ios-ia --provider regles "Liste les fichiers"
```

## Cerveau hybride : Claude + IA locale

ios-ia peut utiliser deux cerveaux :

- **Claude** (gros cerveau, dans le cloud) via la commande officielle `claude -p` de Claude Code ;
- **Ollama** (petit cerveau, 100 % local).

Avec `--provider hybride`, ios-ia essaie Claude d’abord, puis Ollama, puis le moteur de règles hors ligne. Le système continue donc de fonctionner sans Internet ou quand le crédit Claude est épuisé.

```bash
# Une seule fois : installer Claude Code et se connecter avec son compte Claude
claude
# Ensuite
ios-ia --provider hybride "Ouvre Firefox"
```

L’IA locale reste le choix par défaut : rien n’est envoyé au cloud sans que l’utilisateur choisisse `claude` ou `hybride`. Claude ne reçoit aucun outil : comme Ollama, il propose seulement une intention JSON que le courtier d’actions vérifie (avec le mode magique, cette intention peut être une commande à signer).

**Abonnement et conditions d’utilisation.** Chaque personne utilise **son propre** compte Claude, connecté sur sa propre machine avec Claude Code. Avec un forfait Pro ou Max, l’usage de `claude -p` est compté dans le crédit mensuel Agent SDK du forfait. ios-ia ne lit, ne copie et ne partage aucun identifiant. Si la variable `ANTHROPIC_API_KEY` est définie, Claude Code utilise cette clé API (facturée à l’usage) au lieu de l’abonnement.

## Configuration

| Option | Variable d’environnement | Valeur par défaut |
| --- | --- | --- |
| `--provider` (`ollama`, `claude`, `hybride`, `regles`) | `IOS_IA_PROVIDER` | `ollama` |
| `--model` | `IOS_IA_MODEL` | `llama3.2:3b` |
| `--claude-model` | `IOS_IA_CLAUDE_MODEL` | `sonnet` |
| `--ollama-url` | `IOS_IA_OLLAMA_URL` | `http://127.0.0.1:11434` |
| `--execute` | — | `false` |
| `--journal` | `IOS_IA_JOURNAL` | Fichier utilisateur `ios-ia/actions.jsonl` |
| `--permissions` | `IOS_IA_PERMISSIONS` | Fichier utilisateur `ios-ia/permissions.json` |

## Architecture cible

```text
Interface noire et orange
          │
          ▼
 Orchestrateur IA ─────► Claude (option) puis modèle local Ollama
          │ intentions seulement
          ▼
 Client JSONL
          │ stdin / stdout
          ▼
 Processus ios-ia-service ─────► Journal JSONL signé des actions
          │
          ▼
 Fichier permissions.json et confirmation humaine
          │
          ▼
 Courtier d’actions et applications autorisées par système
          │
          ▼
 Applications, fichiers et réglages système
```

L’IA ne reçoit **aucune commande shell générale** : seul le mode magique (désactivé par défaut, réservé à Claude) permet de proposer une commande, que l’humain voit et signe en tapant « oui ». Chaque action possède un schéma, une liste d’arguments autorisés et une politique d’exécution.

## Documentation

- [Guide de l’interface graphique](docs/GUI.md)
- [Guide du terminal IA](docs/TERMINAL.md)
- [Service système et journal](docs/SERVICE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Feuille de route](docs/ROADMAP.md)
- [Direction visuelle](docs/DESIGN.md)
- [Pouvoirs système](docs/POUVOIRS.md)
- [Personnalisation](docs/PERSONNALISATION.md)
- [Banc d’attaques en français](docs/BANC-ATTAQUES.md)
- [Sécurité](SECURITY.md)
- [Contribution](CONTRIBUTING.md)

## Licence

Projet publié sous licence MIT. Voir [LICENSE](LICENSE).
