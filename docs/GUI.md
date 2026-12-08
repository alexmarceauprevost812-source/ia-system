# Interface graphique du bureau IA

La version 0.4 ajoute une application de bureau PC utilisant Tkinter. Elle partage les cerveaux, la mémoire, les permissions et le journal du terminal ; aucun second moteur IA n’est créé.

## Lancer l’interface

```bash
ios-ia-gui
```

Avec le cerveau hybride :

```bash
ios-ia-gui --provider hybride
```

L’ordre reste **Claude → Ollama → règles hors ligne**. Sans sélection explicite de `claude` ou `hybride`, Ollama reste le fournisseur par défaut.

La fenêtre démarre un processus `ios-ia-service` distinct et ne possède aucun courtier d’actions local. Les intentions, le journal et les permissions transitent en JSONL. Lors d’une action réelle, c’est le service qui réclame la confirmation affichée par la fenêtre ; la fermeture de l’interface ferme aussi son processus système.

## Fonctions de la fenêtre

- Conversation en langage naturel avec réponses calculées en arrière-plan.
- **Claude en orange** et **Ollama en bleu ciel**, dans l’indicateur du cerveau actif et dans la conversation.
- Nouvelle conversation avec effacement du contexte du fournisseur actif.
- Journal des vingt dernières actions, actualisé après chaque réponse.
- Fenêtre de permissions par action.
- Confirmation sombre dédiée avant une action réelle, avec **Refuser** comme choix initial.

Pour permettre les actions réelles :

```bash
ios-ia-gui --execute
```

La confirmation reste obligatoire. Sans `--execute`, les ouvertures d’applications sont simulées et journalisées comme telles.

## Fonds temporaires

Le bouton **Fond** fait alterner trois couleurs unies : noir, anthracite et brun orange. Aucune image n’est nécessaire dans cette version. Les fonds seront remplacés ultérieurement par les ressources graphiques définitives, sans modifier le service système.

## Dépendance graphique

Tkinter est fourni avec de nombreuses installations Python. S’il est absent, installe le paquet Tkinter de ta distribution ou de ta version de Python. Le terminal `ios-ia` reste disponible sans interface graphique.

## Journal et confidentialité

L’interface utilise le même fichier que le terminal. Pour une session volatile :

```bash
ios-ia-gui --journal :memory:
```

Les réponses conversationnelles ne sont pas écrites dans le journal. Comme pour le terminal, choisir Claude implique l’envoi de la demande au service Claude configuré sur la machine.
