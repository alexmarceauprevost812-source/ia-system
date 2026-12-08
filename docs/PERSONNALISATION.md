# Personnalisation

Chaque personne peut mettre ios-ia à son image en parlant simplement à l'IA.

| Demande | Action | Permission |
| --- | --- | --- |
| « Mets le thème vert » | `set_theme` | autorisée (ne touche que la configuration d'ios-ia) |
| « Change mon fond d'écran pour lac.png » | `set_wallpaper` | confirmation obligatoire |

## Thèmes

`orange` (par défaut), `bleu-ciel`, `vert`, `violet`, `rouge`, `blanc`.
Les façons de dire courantes sont comprises : « bleu », « bleu ciel », « mauve »…
Dans le terminal, `/themes` affiche un aperçu de chaque couleur.

Le thème est enregistré dans `apparence.json` :

- Windows : `%APPDATA%\ios-ia\apparence.json`
- Linux : `~/.config/ios-ia/apparence.json`

La variable `IOS_IA_CONFIG_DIR` permet de choisir un autre dossier.

## Fond d'écran

- L'image doit être **dans le dossier de travail** : aucun chemin vers l'extérieur.
- Formats acceptés : `.png`, `.jpg`, `.jpeg`, `.webp`, `.bmp`.
- Sans `--execute`, le changement est seulement simulé.
- Avec `--execute`, le terminal demande toujours la permission avant de toucher au bureau.
- Bureaux pris en charge : Windows, GNOME et KDE Plasma.

Comme pour les autres actions, l'IA ne fait que proposer : le courtier vérifie
le thème, le chemin et le format avant toute modification, et refuse sans
même demander la permission si l'action n'est pas valide.
