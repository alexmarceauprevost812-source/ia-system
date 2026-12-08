# Terminal IA

Le terminal interactif est le moyen le plus simple de découvrir ios-ia. Il utilise **Ollama par défaut** et conserve le contexte pendant la session.

## Lancer le terminal

```bash
ios-ia
```

Le terminal démarre automatiquement `ios-ia-service` et lui parle en JSONL. Il ne détient pas de courtier d’actions local. Les confirmations sont demandées par le service puis relayées au terminal, ce qui empêche l’IA de s’accorder elle-même une action.

Tu peux ensuite écrire naturellement :

```text
ios-ia > Bonjour, explique-moi ce que tu peux faire
ios-ia > Liste les fichiers du dossier courant
ios-ia > Ouvre Firefox
```

Pour une seule demande sans ouvrir de session :

```bash
ios-ia "Bonjour, que peux-tu faire ?"
```

## Commandes de la session

| Commande | Utilité |
| --- | --- |
| `/aide` | Afficher le guide d’utilisation |
| `/etat` | Voir le fournisseur d’IA, le modèle et le mode de sécurité |
| `/nouveau` | Effacer le contexte et commencer une nouvelle conversation |
| `/journal` | Afficher les dix dernières actions système |
| `/permissions` | Afficher les permissions par action |
| `/mode` | Expliquer le mode simulation ou exécution |
| `/quitter` | Fermer la session |

Le raccourci `Ctrl+C` interrompt la demande en cours sans supprimer la session. `Ctrl+D` ou la fin de l’entrée standard ferme le terminal.

## Simulation et exécution réelle

Par défaut, les ouvertures d’applications sont simulées. Pour les autoriser :

```bash
ios-ia --execute
```

Même dans ce mode, le terminal affiche l’action demandée et attend une réponse explicite :

```text
L’IA demande à ouvrir firefox. Autoriser cette action ? [o/N]
```

Seules `o`, `oui`, `y` et `yes` autorisent l’action. Toute autre réponse l’annule.

## Si Ollama ne répond pas

1. Vérifie que le serveur fonctionne avec `ollama serve`.
2. Installe le modèle avec `ollama pull llama3.2:3b`.
3. Consulte `/etat` pour vérifier le modèle configuré.
4. Utilise éventuellement `ios-ia --provider regles` pour les commandes hors ligne limitées.

Le moteur de secours ne permet pas une conversation générale. Il reconnaît seulement quelques actions simples.

## Confidentialité

Avec l’adresse Ollama par défaut (`127.0.0.1`), les demandes sont envoyées au service Ollama de ta machine. Le contexte est conservé en mémoire pendant la session et effacé avec `/nouveau` ou à la fermeture. Aucun historique de conversation n’est enregistré par le prototype.

Le journal des actions est séparé de cette mémoire : il conserve les métadonnées des opérations système, mais jamais le texte des réponses conversationnelles. Utilise `--journal :memory:` pour le garder volatil.

## Terminal avec le cerveau hybride

```bash
ios-ia --provider hybride
```

Le terminal essaie Claude, puis Ollama, puis les règles hors ligne. Sous chaque réponse, une ligne `[cerveau : claude]` ou `[cerveau : ollama]` indique quel cerveau a répondu. `/nouveau` efface la mémoire de tous les cerveaux.
