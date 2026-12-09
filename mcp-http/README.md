# ios-ia — MCP HTTP, phase 1

Serveur MCP local en lecture seule, utilisant le SDK officiel et le transport Streamable HTTP.

## Installation et lancement

Prérequis : Node.js 20 ou plus récent. Pour `demander_ollama`, Ollama doit fonctionner localement et le modèle configuré doit être installé.

```sh
# Depuis la racine du dépôt ia-system
cd mcp-http
npm install
ollama pull llama3.2
npm run mcp:http
```

Créer `.env` à partir de `.env.example`, puis remplacer `JETON_MCP` par un secret aléatoire d’au moins 32 caractères. Le fichier `.env` est exclu par `.gitignore` et n’est jamais publié.

Adresse : `http://127.0.0.1:3000/mcp`. Authentification obligatoire : en-tête `Authorization: Bearer <JETON_MCP>`.

## Outils exposés

- `infos_systeme` : OS, mémoire et disque, sans nom de machine ni autre donnée personnelle.
- `lister_dossier` : liste uniquement un chemin relatif contenu dans `partage/`.
- `demander_ollama` : envoie `texte` au modèle local configuré par `OLLAMA_MODELE`.

Aucun outil shell, d’écriture ou de suppression n’est exposé. Les appels sont journalisés dans `logs/mcp.log`, sans enregistrer le jeton ni le texte envoyé à Ollama.

## Tests avec MCP Inspector

Remplacer `<JETON>` par la valeur de `JETON_MCP` dans `.env`.

```sh
# Liste des outils
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --header "Authorization: Bearer <JETON>" --method tools/list --format json --quiet

# Informations système
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --header "Authorization: Bearer <JETON>" --method tools/call --tool-name infos_systeme --format json --quiet

# Liste de partage/
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --header "Authorization: Bearer <JETON>" --method tools/call --tool-name lister_dossier --tool-args-json '{"chemin":"."}' --format json --quiet

# Ollama
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --header "Authorization: Bearer <JETON>" --method tools/call --tool-name demander_ollama --tool-args-json '{"texte":"Bonjour"}' --format json --quiet

# Refus attendu sans jeton
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --method tools/list --format json --quiet --stored-auth-only --connect-timeout 5000
```

Pour l’interface graphique, lancer `npx --yes @modelcontextprotocol/inspector`, choisir **Streamable HTTP**, saisir l’URL ci-dessus et ajouter le même en-tête Authorization.

## Limites de la phase 1

Aucun tunnel HTTPS et aucune connexion à ChatGPT ne sont configurés. Ces éléments appartiennent à la phase 2.
