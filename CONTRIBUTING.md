# Contribuer à ios-ia

Merci de vouloir faire progresser ios-ia. Le projet privilégie de petites étapes vérifiables plutôt que des promesses impossibles à tester.

## Avant de commencer

1. Ouvre une discussion ou un ticket pour décrire le problème.
2. Pour une modification importante, propose d’abord l’architecture et les limites de sécurité.
3. Travaille dans une branche dédiée et conserve des commits ciblés.

## Développement local

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

Le prototype utilise uniquement la bibliothèque standard de Python. Ollama est nécessaire pour tester le fournisseur d’IA réel, mais les tests unitaires ne font aucune requête réseau.

## Règles essentielles

- Ne jamais présenter le prototype comme un OS démarrable tant qu’une image amorçable n’existe pas.
- Ne jamais donner à un modèle un accès shell arbitraire.
- Ajouter une validation et des tests pour chaque nouvelle action système.
- Conserver la simulation par défaut pour toute action ayant un effet sur la machine.
- Documenter les données envoyées à un fournisseur d’IA externe.
- Écrire les messages destinés aux utilisateurs en français clair.

## Portée d’une bonne première contribution

- Améliorer les messages d’erreur.
- Ajouter un test de sécurité.
- Documenter l’installation d’Ollama sur une distribution Linux.
- Proposer une maquette originale de l’interface noire et orange.
