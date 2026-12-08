# Architecture

## Objectif

Construire par couches un environnement Linux dont l’IA locale est l’interface principale, tout en gardant des services système classiques, testables et indépendants du modèle.

## Vue d’ensemble

```mermaid
flowchart TD
    UI[Terminal ou interface graphique] --> Agent[Orchestrateur IA sans courtier]
    Agent --> Claude[Claude optionnel]
    Agent --> Ollama[Ollama / modèle local]
    Agent --> Client[Client JSONL]
    Client <-->|stdin / stdout| Process[Processus ios-ia-service]
    Process --> Service[SystemService]
    Service --> Policy[permissions.json]
    Service --> Journal[Journal JSONL signé]
    Policy --> Broker[Courtier d’actions]
    Broker --> Apps[Applications autorisées par système]
    Broker --> Files[Fichiers confinés]
    Broker --> Settings[Réglages]
```

## Composants actuels

### Interface graphique et terminal

La fenêtre Tkinter et le terminal partagent le même type d’agent et un client JSONL, mais chaque session démarre son propre processus `ios-ia-service`. Ils ne construisent pas de `SystemService` local et ne possèdent pas de courtier d’actions. L’interface graphique exécute les demandes IA dans un fil d’arrière-plan et revient au fil principal pour les confirmations et les mises à jour visuelles. Claude est affiché en orange et Ollama en bleu ciel.

Le terminal guide l’utilisateur, conserve le contexte de la session et affiche les erreurs du modèle. Les commandes commençant par `/` sont locales et ne sont jamais envoyées à l’IA. En mode réel, une confirmation humaine précède chaque action avec effet de bord.

### Planificateur Ollama

Le planificateur envoie la demande, l’historique limité de la session et le contrat d’actions au modèle local. Il attend uniquement un objet JSON et refuse les réponses mal formées. Aucune sortie du modèle n’est exécutée comme du code.

### Planificateur Claude et mode hybride

`ClaudePlanner` appelle la commande officielle `claude -p` avec le même contrat d’actions, sans aucun outil. `HybridPlanner` essaie plusieurs planificateurs dans l’ordre (Claude, puis Ollama) et passe au suivant si l’un est absent ou échoue. Si tous échouent, l’agent utilise le moteur de secours.

### Moteur de secours

Un interpréteur limité reconnaît quelques demandes simples lorsque le modèle n’est pas disponible. Il ne remplace pas l’IA et ne prétend pas comprendre une conversation générale.

### Service système et permissions

`SystemService` vit uniquement dans le processus `ios-ia-service` pour les interfaces utilisateur. Il ne dépend d’aucun cerveau IA. Le client JSONL transmet les intentions, les demandes de lecture et les réponses de confirmation. La politique est chargée depuis `permissions.json` : autorisation, confirmation ou refus, avec refus systématique de toute action absente. Le service émet lui-même la demande de confirmation ; un prétendu accord inclus dans la requête initiale est ignoré.

### Journal des actions

Le journal enregistre la date, l’action, ses arguments filtrés, la décision, le statut et le cerveau utilisé. Il ne conserve pas les messages de conversation. Le terminal consulte les événements avec `/journal` et affiche la politique avec `/permissions`.

### Courtier d’actions

Le courtier exécute uniquement les opérations techniques validées par le service :

| Action | Effet | Exécution par défaut |
| --- | --- | --- |
| `respond` | Afficher une réponse | Immédiate |
| `list_files` | Lire un dossier confiné | Immédiate |
| `show_settings` | Afficher la configuration non sensible | Immédiate |
| `open_application` | Ouvrir une application autorisée | Simulée |

Les applications ont des listes distinctes sous Linux et Windows. Le courtier accepte uniquement un nom exact de la liste courante et ne transmet jamais de chemin ou d’argument fourni par l’IA.

## Architecture système visée

1. **Base Linux** : noyau, pilotes, gestion de paquets et mises à jour.
2. **Services système** : fichiers, réseau, applications, notifications et réglages.
3. **Service d’actions** : API stable, permissions et audit.
4. **Orchestrateur IA** : mémoire limitée, outils autorisés et gestion du contexte.
5. **Interface** : session graphique originale, panneau IA et centre de permissions.

Le matériel mobile sera étudié seulement après la validation du prototype sur PC et dans une machine virtuelle.
