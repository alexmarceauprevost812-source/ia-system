# Sécurité

## Modèle de confiance

Le modèle d’IA est considéré comme **non fiable**. Sa sortie est une proposition, jamais une autorisation. Le courtier d’actions valide le nom de l’action, ses arguments, les chemins et les applications avant toute opération.

## Garanties du prototype

- Aucune évaluation de code produit par l’IA.
- Aucune commande shell arbitraire.
- Liste limitée d’applications ouvrables.
- Chemins de fichiers confinés au dossier de travail.
- Simulation par défaut des actions avec effet de bord.
- Connexion par défaut uniquement à `127.0.0.1` pour Ollama.

Ces protections sont un point de départ, pas encore un bac à sable complet. N’utilise pas ce prototype pour administrer une machine critique.

## Signaler une vulnérabilité

Ne publie pas d’exploit fonctionnel dans un ticket public. Contacte d’abord le mainteneur du dépôt avec :

- la version concernée ;
- les étapes de reproduction ;
- l’impact potentiel ;
- une suggestion de correction, si disponible.

## Journalisation future

Les versions suivantes devront enregistrer les actions demandées, autorisées, refusées et exécutées sans enregistrer inutilement le contenu privé des conversations.
