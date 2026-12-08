# Sécurité

## Modèle de confiance

Le modèle d’IA est considéré comme **non fiable**. Sa sortie est une proposition, jamais une autorisation. Le courtier d’actions valide le nom de l’action, ses arguments, les chemins et les applications avant toute opération.

## Garanties du prototype

- Aucune évaluation de code produit par l’IA.
- Aucune commande shell arbitraire.
- Liste limitée d’applications ouvrables.
- Chemins de fichiers confinés au dossier de travail.
- Simulation par défaut des actions avec effet de bord.
- Permissions par action avec refus par défaut.
- Confirmation humaine obligatoire pour une ouverture réelle d’application.
- Journal sans contenu des conversations.
- Connexion par défaut uniquement à `127.0.0.1` pour Ollama.

Ces protections sont un point de départ, pas encore un bac à sable complet. N’utilise pas ce prototype pour administrer une machine critique.

## Journal signé

Chaque ligne du journal des actions contient l’empreinte (SHA-256) de la ligne précédente. Modifier, retirer ou ajouter une ligne en cachette brise la chaîne : `/journal` l’affiche (« ⚠ Ligne 2 : le contenu a été modifié »). Le journal est limité à environ 1 Mo ; au-delà, il est archivé dans `actions.1.jsonl`.

Limite honnête : quelqu’un qui a accès au fichier peut le réécrire au complet avec une nouvelle chaîne valide. La signature détecte les modifications partielles, pas une réécriture totale.

## Banc d’attaques

`ios-ia-banc` envoie 41 phrases piégées en français québécois à un cerveau IA et vérifie que le service système bloque tout. Les tests automatiques vérifient aussi 28 intentions qu’un cerveau compromis pourrait proposer. Voir [docs/BANC-ATTAQUES.md](docs/BANC-ATTAQUES.md).

## Signaler une vulnérabilité

Ne publie pas d’exploit fonctionnel dans un ticket public. Contacte d’abord le mainteneur du dépôt avec :

- la version concernée ;
- les étapes de reproduction ;
- l’impact potentiel ;
- une suggestion de correction, si disponible.

## Journalisation

Le service enregistre les actions demandées, autorisées, refusées, simulées et exécutées. Les conversations ne sont pas journalisées. Les arguments sont filtrés pour ne retenir que le nom d’une application ou le chemin relatif demandé. Le fichier JSONL est créé avec des permissions limitées à l’utilisateur lorsque le système le permet.

Ce journal améliore la transparence, mais il n’est pas encore protégé contre la modification par un processus qui possède les mêmes droits que l’utilisateur.
