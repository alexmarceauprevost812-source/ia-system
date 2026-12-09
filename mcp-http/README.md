# ios-ia — MCP HTTP, phases 1 et 2

Serveur MCP local avec trois outils en lecture seule, Bearer fixe pour MCP Inspector en local, OAuth 2.1 + PKCE pour ChatGPT, et tunnel HTTPS manuel avec cloudflared.

## 1. Installation

Prérequis : Node.js 20 ou plus récent. Ollama est facultatif, sauf pour utiliser `demander_ollama`.

```sh
cd mcp-http
npm install
cp .env.example .env
```

Dans `.env`, remplacer obligatoirement :

- `JETON_MCP` : secret aléatoire d’au moins 32 caractères, réservé à MCP Inspector en local ;
- `PHRASE_SECRETE` : phrase d’approbation OAuth d’au moins 20 caractères.

Pour Ollama :

```sh
ollama pull llama3.2
```

Le fichier `.env`, les journaux et `data/` sont exclus de Git. Les jetons OAuth sont stockés uniquement sous forme de hachages SHA-256 dans `data/oauth-tokens.json`.

## 2. Démarrer le serveur local

Terminal 1 :

```sh
npm run mcp:http
```

Adresse locale : `http://127.0.0.1:3000/mcp`.

Outils exposés, sans aucun autre outil :

- `infos_systeme` ;
- `lister_dossier`, limité à `partage/` ;
- `demander_ollama`.

### MCP Inspector local avec le Bearer de la phase 1

Remplacer `<JETON>` par `JETON_MCP` :

```sh
npx --yes @modelcontextprotocol/inspector --cli http://127.0.0.1:3000/mcp --transport http --header "Authorization: Bearer <JETON>" --method tools/list
```

Le Bearer fixe est refusé lorsqu’il arrive par le tunnel : Internet doit utiliser OAuth.

## 3. Ouvrir le tunnel HTTPS manuellement

Terminal 2 :

```sh
npm run mcp:tunnel
```

Le premier lancement télécharge le binaire cloudflared. Ensuite, le script affiche :

```text
URL PUBLIQUE MCP : https://<nom-changeant>.trycloudflare.com/mcp
AVERTISSEMENT : ton serveur est joignable depuis Internet tant que ce tunnel tourne.
```

L’URL change à chaque tunnel. Le serveur lit `data/tunnel.json` pour autoriser uniquement l’hôte du tunnel actif, en plus de `127.0.0.1` et `localhost`. Aucun service Windows, tunnel permanent ou démarrage automatique n’est installé.

## 4. Brancher ChatGPT avec OAuth

**La connexion à votre compte ChatGPT n’a pas été testée par Kimi.** Voici les étapes à effectuer vous-même :

1. Démarrer `npm run mcp:http` puis `npm run mcp:tunnel`.
2. Dans ChatGPT, ouvrir **Réglages > mode développeur**.
3. Choisir **ajouter un serveur MCP**.
4. Saisir l’URL publique affichée par le tunnel, **avec `/mcp` à la fin**.
5. Choisir **OAuth** comme méthode d’authentification.
6. Lorsque la page d’autorisation ios-ia s’ouvre, saisir `PHRASE_SECRETE` et approuver.
7. Vérifier que seuls `infos_systeme`, `lister_dossier` et `demander_ollama` apparaissent.

Le serveur prend en charge la découverte OAuth, l’enregistrement dynamique du client, PKCE S256, les jetons d’accès d’une heure et le rafraîchissement avec rotation. Les redirections sont limitées à `https://chatgpt.com` et aux adresses loopback HTTP.

## 5. Tester OAuth avec MCP Inspector

Avec le tunnel actif :

```sh
npx --yes @modelcontextprotocol/inspector --cli --server-url https://<nom-changeant>.trycloudflare.com/mcp --transport http --method tools/list --relogin
```

Dans un terminal non interactif, ajouter `MCP_AUTO_OPEN_ENABLED=true` sous macOS/Linux, ou définir cette variable dans le terminal Windows. Ouvrir le lien affiché, saisir la phrase secrète, puis Inspector termine le callback, l’échange PKCE et l’appel MCP.

Test d’intégration local, sans afficher les jetons :

```sh
node tests/oauth-integration.mjs
```

## 6. Révocation et arrêt complet

Révoquer immédiatement tous les jetons d’accès et de rafraîchissement, même si le serveur tourne :

```sh
npm run mcp:revoquer
```

Pour tout couper :

1. `Ctrl+C` dans le terminal du tunnel : le serveur n’est plus joignable depuis Internet ;
2. `Ctrl+C` dans le terminal du serveur : le MCP local s’arrête ;
3. `npm run mcp:revoquer` si les jetons doivent aussi être invalidés.

## Protections

- 60 requêtes/minute/IP, puis HTTP 429 ;
- cinq échecs de phrase secrète en 15 minutes, puis blocage IP pendant 15 minutes ;
- protection DNS rebinding du SDK activée avec liste d’hôtes restreinte ;
- journal `logs/mcp.log` avec date, IP, outil ou route OAuth et résultat ;
- aucun jeton, texte Ollama ou phrase secrète dans le journal ;
- aucun outil shell, d’écriture ou de suppression.
