<p align="center"><img src="docs/logo-ios-ia.png" alt="Logo ios-ia : un cerveau moitié orange (Claude), moitié bleu ciel (IA locale)" width="200"></p>

<h1 align="center">ios-ia</h1>

<p align="center">
  <b>Ton ordi, avec l’IA au centre.</b><br>
  Un système open source pensé autour de l’intelligence artificielle locale · Produit du Québec ⚜️
</p>

<p align="center">
  <a href="#-installer">Installer</a> ·
  <a href="#-premiers-pas">Premiers pas</a> ·
  <a href="#-mode-magique-claude-propose-tu-décides">Mode magique</a> ·
  <a href="#-documentation">Documentation</a>
</p>

> **État actuel : prototype 0.4 en espace utilisateur.** ios-ia s’installe par-dessus Windows ou Linux. Ce n’est pas encore un système d’exploitation qui démarre tout seul : c’est une interface graphique de bureau, un terminal IA, un cerveau hybride (Claude + IA locale) et un service système séparé, avec permissions et journal.

---

## 🚀 Installer

### Windows : une seule commande

Ouvre **PowerShell** (pas besoin d’être administrateur) et colle :

```powershell
iex ((irm https://raw.githubusercontent.com/alexmarceauprevost812-source/ia-system/main/install.ps1) -replace '^﻿','')
```

L’installateur :

1. vérifie Python 3.11+ (et propose de l’installer avec `winget` s’il manque) ;
2. installe ios-ia dans ton compte, dans `%LOCALAPPDATA%\ios-ia`, sans droits d’administrateur ;
3. ajoute ios-ia au menu Démarrer et sur le bureau ;
4. lance **l’îlot** (la pastille ios-ia en haut au centre) au démarrage de Windows ;
5. ajoute le raccourci **Ctrl+Alt+I** et les commandes `ios-ia` et `ios-ia-maj`.

Rien n’est envoyé nulle part : tes réglages et ton journal restent dans `%APPDATA%\ios-ia`. Tu peux [lire le script](install.ps1) avant de le lancer.

| Pour… | Commande |
| --- | --- |
| Mettre à jour | `ios-ia-maj` (ou relancer la commande d’installation) |
| Tout enlever | `ios-ia-maj -Desinstaller` |

### Linux, LexOS ou WSL2

Prérequis : Python 3.11+, Git et [Ollama](https://ollama.com/).

```bash
git clone https://github.com/alexmarceauprevost812-source/ia-system.git
cd ia-system
python -m pip install -e .
ollama pull llama3.2:3b
```

Si Ollama ne tourne pas déjà, démarre-le dans un autre terminal :

```bash
ollama serve
```

### Windows sans Python (.exe)

GitHub fabrique trois programmes Windows à chaque mise à jour de `main` :

| Programme | Rôle |
| --- | --- |
| `ios-ia.exe` | le terminal IA |
| `ios-ia-bureau.exe` | l’interface graphique (cerveau hybride par défaut) |
| `ios-ia-banc.exe` | le banc d’attaques en français |

Pour les obtenir : onglet **Actions** → **Version Windows** → dernière exécution réussie → **ios-ia-windows** (zip). Les versions officielles (étiquettes `v*`) sont aussi dans **Releases**.

> Claude Code et Ollama s’installent séparément. Sans eux, ios-ia fonctionne quand même avec ses règles hors ligne.

---

## 👋 Premiers pas

| Pour… | Fais… |
| --- | --- |
| Ouvrir la pastille, n’importe où (Windows) | **Ctrl+Alt+I** |
| Ouvrir l’interface graphique | `ios-ia-gui` ou **ios-ia** dans le menu Démarrer |
| Ouvrir le terminal IA | `ios-ia` |
| Voir toutes les commandes | `/aide` dans le terminal |

Parle-lui normalement, ou envoie une demande unique :

```bash
ios-ia "Bonjour, que peux-tu faire ?"
ios-ia "Ouvre Firefox"
ios-ia "Liste les fichiers du dossier courant"
```

Par défaut, les ouvertures d’applications sont **simulées**. Pour qu’elles se fassent pour vrai, ajoute `--execute` : ios-ia te demandera ta confirmation avant chaque action.

```bash
ios-ia --execute "Ouvre Firefox"
```

Sans Ollama ni Claude, le moteur de secours comprend quelques commandes simples :

```bash
ios-ia --provider regles "Liste les fichiers"
```

---

## 🎬 Démos

| 👁️ La vue | 🖥️ Le bureau |
| --- | --- |
| [![La vue : Claude demande à voir l’écran, tu vois la capture exacte, tu tapes « oui »](site/vue-affiche.jpg)](site/vue.mp4) | [![Le bureau ios-ia sous Windows : pastille, docks et journal des actions](site/bureau-affiche.jpg)](site/bureau.mp4) |
| Claude demande à voir l’écran, tu vois la capture exacte, tu tapes « oui », il décrit. | Mode fenêtre (pouvoirs, journal des actions), puis mode bureau avec la pastille et les docks. |

Clique sur une image pour voir la vidéo.

---

## ✨ Ce que ios-ia sait faire (version 0.4)

ios-ia repose sur trois principes :

- **IA par défaut** : l’IA est la porte d’entrée du système.
- **Local d’abord** : avec le modèle local, tes données et tes demandes restent sur ta machine.
- **Pouvoir limité** : l’IA produit seulement une *intention* ; un courtier d’actions la vérifie avant de faire quoi que ce soit.

**Interface**
- Interface graphique noire et orange (`ios-ia-gui`), îlot et pastille en haut de l’écran.
- Indicateur du cerveau actif : Claude en orange, Ollama en bleu ciel.
- Conversation sans blocage de la fenêtre, avec mémoire de session (`/nouveau` pour l’effacer).
- Terminal interactif guidé en orange (`ios-ia`).

**Sécurité**
- Service système séparé (`ios-ia-service`), utilisé obligatoirement par le terminal et l’interface.
- Confirmation humaine relayée par le service : l’IA ne peut pas s’accorder une action elle-même.
- Permissions lisibles dans `permissions.json` ; toute action absente est refusée (`/permissions` pour les voir).
- Journal des actions signé, sans le contenu des conversations (`/journal` pour le consulter).
- Applications autorisées par système (sous Windows : Notepad, Explorateur, Edge, Code…), sans chemin ni argument venant de l’IA.
- Navigation limitée au dossier de travail.

**Actions de base**
- Ouvrir une application autorisée, lister des fichiers, afficher la configuration.
- Tests automatisés sans dépendance externe.

---

## 🪄 Mode magique (Claude propose, tu décides)

Avec le cerveau **Claude**, ios-ia peut proposer une vraie commande quand aucun pouvoir connu ne suffit. Tu gardes toujours le dernier mot.

- **Désactivé par défaut** : Réglages › « Mode magique », ou `ios-ia --mode-magique oui`.
- Chaque commande est **montrée telle quelle** et ne s’exécute que si tu **tapes le mot « oui »** au complet (c’est ta signature : un clic ou « o » ne suffit pas).

| Niveau | Exemple | Pour accepter |
| --- | --- | --- |
| 🟢 Regarde seulement | lister, lire | taper « oui » |
| 🟠 Modifie quelque chose | créer, renommer | taper « oui » |
| 🔴 Dangereux | effacer un fichier précis, fermer un programme, redémarrer | taper « OUI » en majuscules |
| ⛔ Interdit, même signé | sudo, disques, code caché ou téléchargé (`curl \| sh`), secrets, effacement en masse (`~`, `/`, `*`, dossier courant) | impossible |

Les autres garde-fous :

- **Effacer** : tu retapes le nom de ce qui sera effacé (copier-coller permis), et ça va à la corbeille.
- **Règle du trio mortel** : si la conversation contient du contenu pas fiable (texte collé, lien, fichier téléchargé), plus aucune commande réseau n’est permise, et une modification demande « OUI ».
- **Plans** de 2 à 6 commandes, signés une seule fois ; la pastille montre l’étape en cours et **■ ARRÊTER** coupe la commande.
- **La cage** (LexOS / Linux / WSL2, avec `bubblewrap`) : la commande voit le système en lecture seule, écrit seulement dans le dossier visé et n’a pas Internet sauf si elle en a besoin.
- **↩️ Annuler** : une copie de sécurité est faite avant chaque modification ; « Annuler cette action » (ou dire « annule ») remet tout comme avant.
- **👁️ La vue** : Claude peut demander à voir ton écran ; tu vois la capture exacte avant, tu tapes « oui », elle part sans aucun outil et elle est effacée tout de suite. La conversation devient alors « pas fiable ».
- L’IA locale (Ollama) ne peut **jamais** proposer de commande : le service la refuse.
- Au plus 10 commandes par minute, durée limitée (2 min), sortie limitée, et chaque commande est inscrite au journal.

---

## 🧠 Cerveau hybride : Claude + IA locale

| Cerveau | Où | Couleur |
| --- | --- | --- |
| **Claude**, le gros cerveau | dans le cloud, avec la commande officielle `claude -p` de Claude Code | 🟠 orange |
| **Ollama**, le petit cerveau | 100 % local | 🔵 bleu ciel |

Avec `--provider hybride`, ios-ia essaie Claude d’abord, puis Ollama, puis les règles hors ligne. Il continue donc de fonctionner sans Internet ou quand le crédit Claude est épuisé.

```bash
# Une seule fois : installer Claude Code et te connecter avec ton compte Claude
claude
# Ensuite
ios-ia --provider hybride "Ouvre Firefox"
```

En ligne de commande, l’IA locale reste le choix par défaut : rien ne part dans le cloud sans que tu choisisses `claude` ou `hybride`. (L’installateur Windows règle l’îlot et la commande `ios-ia` en mode `hybride`.) Claude ne reçoit aucun outil : comme Ollama, il propose seulement une intention que le courtier d’actions vérifie.

**Abonnement et conditions d’utilisation.** Chaque personne utilise **son propre** compte Claude, connecté sur sa propre machine avec Claude Code. Avec un forfait Pro ou Max, l’usage de `claude -p` est compté dans le crédit mensuel Agent SDK du forfait. ios-ia ne lit, ne copie et ne partage aucun identifiant. Si la variable `ANTHROPIC_API_KEY` est définie, Claude Code utilise cette clé API (facturée à l’usage) au lieu de l’abonnement.

---

## ⚙️ Configuration

| Option | Variable d’environnement | Valeur par défaut |
| --- | --- | --- |
| `--provider` (`ollama`, `claude`, `hybride`, `regles`) | `IOS_IA_PROVIDER` | `ollama` |
| `--model` | `IOS_IA_MODEL` | `llama3.2:3b` |
| `--claude-model` | `IOS_IA_CLAUDE_MODEL` | `sonnet` |
| `--ollama-url` | `IOS_IA_OLLAMA_URL` | `http://127.0.0.1:11434` |
| `--execute` | — | `false` |
| `--journal` | `IOS_IA_JOURNAL` | fichier utilisateur `ios-ia/actions.jsonl` |
| `--permissions` | `IOS_IA_PERMISSIONS` | fichier utilisateur `ios-ia/permissions.json` |

---

## 🏗️ Architecture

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

L’IA ne reçoit **aucune commande shell générale**. Seul le mode magique (désactivé par défaut, réservé à Claude) permet de proposer une commande, que tu vois et signes en tapant « oui ». Chaque action possède un schéma, une liste d’arguments autorisés et une politique d’exécution.

Le projet est indépendant d’Apple et ne cherche pas à copier iOS.

---

## 📚 Documentation

| Guide | Contenu |
| --- | --- |
| [Interface graphique](docs/GUI.md) | fenêtres, îlot, docks |
| [Terminal IA](docs/TERMINAL.md) | commandes et usage |
| [Service système et journal](docs/SERVICE.md) | `ios-ia-service`, journal signé |
| [Pouvoirs système](docs/POUVOIRS.md) | ce que l’IA a le droit de faire |
| [Personnalisation](docs/PERSONNALISATION.md) | thèmes, fonds, réglages |
| [Banc d’attaques](docs/BANC-ATTAQUES.md) | tests de sécurité en français |
| [Architecture](docs/ARCHITECTURE.md) | comment tout s’emboîte |
| [Direction visuelle](docs/DESIGN.md) | couleurs et style |
| [Feuille de route](docs/ROADMAP.md) | la suite du projet |
| [Sécurité](SECURITY.md) | modèle de confiance et garanties |
| [Contribuer](CONTRIBUTING.md) | participer au projet |

---

## 📄 Licence

Projet publié sous licence MIT. Voir [LICENSE](LICENSE).
