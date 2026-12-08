# Pouvoirs système

Les pouvoirs sont des actions qu'ios-ia peut faire sur ton ordi. L'IA ne fait
que les **proposer** ; le service système vérifie chaque demande, applique les
permissions et note l'action dans le journal signé. Les résultats (noms de
fichiers, de programmes…) vont à toi seulement : ils ne sont jamais renvoyés
au cerveau IA.

| Demande | Action | Permission | Effet |
| --- | --- | --- | --- |
| « Pourquoi mon ordi est lent ? » | `system_status` | autorisée | Lecture : processeur, mémoire, disque, carte graphique NVIDIA, programmes qui prennent le plus de mémoire, nombre de jours sans redémarrer, et un diagnostic en mots simples |
| « Qu'est-ce qui prend de la place ? » | `biggest_files` | autorisée | Lecture : les 10 plus gros fichiers (50 Mo et plus) de tes dossiers personnels. ios-ia n'efface rien |
| « Trouve ma facture Hydro » | `find_files` | autorisée | Lecture : recherche par nom (accents et majuscules ignorés), fichiers cachés exclus. La recherche n'est pas gardée dans le journal |
| « Ouvre mes téléchargements » | `open_folder` | confirmation | Ouvre un dossier personnel connu : téléchargements, documents, images, bureau, vidéos, musique. Aucun autre chemin |
| « Range mes téléchargements » | `organize_downloads` | confirmation | Classe par type (Images, Documents, Vidéos, Musique, Archives, Programmes, Code). La confirmation montre le plan avant |
| « Annule le rangement » | `undo_organize` | confirmation | Remet chaque fichier à sa place d'origine |

## Le rangement est prudent

- Rien n'est jamais effacé ni écrasé : un fichier qui existe déjà devient « facture (2).pdf ».
- Restent en place : les dossiers, les raccourcis, les fichiers cachés, les
  téléchargements en cours (`.crdownload`, `.part`…), les fichiers modifiés dans
  les 2 dernières minutes et les types inconnus.
- Chaque rangement laisse un reçu dans le dossier de configuration
  (`rangements/`) ; « annule le rangement » s'en sert. Un reçu qui pointe hors
  du dossier Téléchargements est refusé.

## Recherche et gros fichiers

Seulement dans tes dossiers personnels (Bureau, Documents, Téléchargements,
Images, Vidéos, Musique, y compris leur version OneDrive), 5 niveaux de
profondeur au plus, et pas plus de 6 secondes de recherche.

## Activer les nouveaux pouvoirs

Si ton fichier `permissions.json` a été créé avant ces pouvoirs, ils sont
refusés : une action absente du fichier est toujours refusée. Pour les ajouter
avec leur permission par défaut, sans changer tes réglages :

```bash
ios-ia --maj-permissions
```
