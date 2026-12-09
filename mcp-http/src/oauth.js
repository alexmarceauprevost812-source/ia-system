import crypto from 'node:crypto';
import {
  AccessDeniedError,
  InvalidClientMetadataError,
  InvalidGrantError,
  InvalidScopeError,
  InvalidTokenError,
} from '@modelcontextprotocol/sdk/server/auth/errors.js';
import { CHEMINS, ETAT_JETONS_VIDE, ecrireJson, lireJson } from './stockage.js';

const DUREE_ACCES_SECONDES = 60 * 60;
const DUREE_REFRESH_SECONDES = 30 * 24 * 60 * 60;
const DUREE_CODE_MS = 10 * 60 * 1000;
const FENETRE_ECHECS_MS = 15 * 60 * 1000;
const MAX_ECHECS = 5;

function hacher(valeur) {
  return crypto.createHash('sha256').update(valeur).digest('hex');
}

function jetonOpaque() {
  return crypto.randomBytes(48).toString('base64url');
}

function maintenantSecondes() {
  return Math.floor(Date.now() / 1000);
}

function secretIdentique(recu, attendu) {
  const a = Buffer.from(recu);
  const b = Buffer.from(attendu);
  return a.length === b.length && crypto.timingSafeEqual(a, b);
}

function html(texte) {
  return String(texte)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function redirectionAutorisee(valeur) {
  try {
    const url = new URL(valeur);
    if (url.username || url.password || url.hash) return false;
    if (url.protocol === 'https:' && url.hostname === 'chatgpt.com') return true;
    return url.protocol === 'http:' && ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname);
  } catch {
    return false;
  }
}

function purgerJetons(etat, maintenant) {
  for (const [hash, jeton] of Object.entries(etat.access)) {
    if (jeton.expiresAt <= maintenant) delete etat.access[hash];
  }
  for (const [hash, jeton] of Object.entries(etat.refresh)) {
    if (jeton.expiresAt <= maintenant) delete etat.refresh[hash];
  }
}

export class FournisseurOAuthLocal {
  #phraseSecrete;
  #obtenirIp;
  #codes = new Map();
  #echecs = new Map();

  constructor(phraseSecrete, obtenirIp) {
    this.#phraseSecrete = phraseSecrete;
    this.#obtenirIp = obtenirIp;
    this.skipLocalPkceValidation = false;
    this.clientsStore = {
      getClient: async (clientId) => {
        const clients = await lireJson(CHEMINS.clients, {});
        return clients[clientId];
      },
      registerClient: async (client) => {
        if (!client.redirect_uris.every(redirectionAutorisee)) {
          throw new InvalidClientMetadataError(
            'Redirection refusée : seuls chatgpt.com et les adresses loopback sont autorisés.',
          );
        }
        const clientPublic = {
          ...client,
          token_endpoint_auth_method: 'none',
          grant_types: ['authorization_code', 'refresh_token'],
          response_types: ['code'],
          client_secret: undefined,
          client_secret_expires_at: undefined,
        };
        const clients = await lireJson(CHEMINS.clients, {});
        clients[client.client_id] = clientPublic;
        await ecrireJson(CHEMINS.clients, clients);
        return clientPublic;
      },
    };
  }

  #page(parametres, message = '') {
    const champs = [
      'response_type',
      'client_id',
      'redirect_uri',
      'code_challenge',
      'code_challenge_method',
      'scope',
      'state',
      'resource',
    ];
    const caches = champs
      .filter((nom) => typeof parametres[nom] === 'string')
      .map((nom) => `<input type="hidden" name="${nom}" value="${html(parametres[nom])}">`)
      .join('\n');
    return `<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Autorisation ios-ia</title>
<style>body{font-family:system-ui;max-width:36rem;margin:4rem auto;padding:0 1rem;background:#111827;color:#f9fafb}main{background:#1f2937;padding:2rem;border-radius:1rem}input,button{box-sizing:border-box;width:100%;padding:.8rem;margin:.5rem 0;border-radius:.5rem;border:1px solid #6b7280}button{background:#2563eb;color:white;border:0;cursor:pointer}.erreur{color:#fca5a5}</style></head>
<body><main><h1>Autoriser l’accès à ios-ia</h1>
<p>Cette autorisation concerne uniquement les trois outils MCP en lecture seule.</p>
${message ? `<p class="erreur">${html(message)}</p>` : ''}
<form method="post" action="/authorize">${caches}
<label for="phrase">Phrase secrète</label>
<input id="phrase" name="phrase" type="password" required minlength="20" autocomplete="off" autofocus>
<button type="submit">Approuver</button></form></main></body></html>`;
  }

  async authorize(client, params, res) {
    const req = res.req;
    const source = req.method === 'POST' ? req.body : req.query;
    if (params.scopes?.some((scope) => scope !== 'mcp')) {
      throw new InvalidScopeError('Seul le scope mcp est accepté.');
    }
    if (!redirectionAutorisee(params.redirectUri)) {
      throw new AccessDeniedError('URI de redirection refusée.');
    }
    if (req.method !== 'POST') {
      res.status(200).set('Cache-Control', 'no-store').send(this.#page(source));
      return;
    }

    const ip = this.#obtenirIp(req);
    const maintenant = Date.now();
    let echecs = this.#echecs.get(ip);
    if (echecs && maintenant - echecs.debut > FENETRE_ECHECS_MS) {
      this.#echecs.delete(ip);
      echecs = undefined;
    }
    if (echecs?.bloqueJusqua > maintenant) {
      const minutes = Math.ceil((echecs.bloqueJusqua - maintenant) / 60000);
      res.status(429).set('Retry-After', String(Math.ceil((echecs.bloqueJusqua - maintenant) / 1000)))
        .send(this.#page(source, `Trop d’échecs. Réessayez dans ${minutes} minute(s).`));
      return;
    }

    if (!secretIdentique(String(source.phrase ?? ''), this.#phraseSecrete)) {
      const depart = echecs?.debut ?? maintenant;
      const nombre = (echecs?.nombre ?? 0) + 1;
      const bloqueJusqua = nombre >= MAX_ECHECS ? maintenant + FENETRE_ECHECS_MS : 0;
      this.#echecs.set(ip, { debut: depart, nombre, bloqueJusqua });
      const message = bloqueJusqua
        ? 'Cinquième échec : cette adresse IP est bloquée pendant 15 minutes.'
        : `Phrase secrète refusée. Tentative ${nombre} sur ${MAX_ECHECS}.`;
      res.status(403).set('Cache-Control', 'no-store').send(this.#page(source, message));
      return;
    }

    this.#echecs.delete(ip);
    for (const [hash, code] of this.#codes) {
      if (code.expiresAt <= maintenant) this.#codes.delete(hash);
    }
    const code = jetonOpaque();
    this.#codes.set(hacher(code), {
      clientId: client.client_id,
      redirectUri: params.redirectUri,
      codeChallenge: params.codeChallenge,
      scopes: params.scopes?.length ? params.scopes : ['mcp'],
      resource: params.resource?.href ?? null,
      expiresAt: maintenant + DUREE_CODE_MS,
    });
    const cible = new URL(params.redirectUri);
    cible.searchParams.set('code', code);
    if (params.state) cible.searchParams.set('state', params.state);
    res.redirect(302, cible.href);
  }

  #codeValide(client, authorizationCode) {
    const hash = hacher(authorizationCode);
    const code = this.#codes.get(hash);
    if (!code || code.expiresAt <= Date.now() || code.clientId !== client.client_id) {
      throw new InvalidGrantError('Code d’autorisation invalide ou expiré.');
    }
    return { hash, code };
  }

  async challengeForAuthorizationCode(client, authorizationCode) {
    return this.#codeValide(client, authorizationCode).code.codeChallenge;
  }

  async exchangeAuthorizationCode(client, authorizationCode, _codeVerifier, redirectUri) {
    const { hash, code } = this.#codeValide(client, authorizationCode);
    if (redirectUri !== undefined && redirectUri !== code.redirectUri) {
      throw new InvalidGrantError('redirect_uri ne correspond pas à celui de l’autorisation.');
    }
    this.#codes.delete(hash);
    return this.#emettreJetons(client.client_id, code.scopes, code.resource);
  }

  async exchangeRefreshToken(client, refreshToken, scopes, resource) {
    const etat = await lireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
    const hash = hacher(refreshToken);
    const existant = etat.refresh[hash];
    if (!existant || existant.clientId !== client.client_id || existant.expiresAt <= maintenantSecondes()) {
      throw new InvalidGrantError('Jeton de rafraîchissement invalide, révoqué ou expiré.');
    }
    if (resource && existant.resource && resource.href !== existant.resource) {
      throw new InvalidGrantError('La ressource demandée ne correspond pas au jeton.');
    }
    const nouveauxScopes = scopes?.length ? scopes : existant.scopes;
    if (nouveauxScopes.some((scope) => scope !== 'mcp' || !existant.scopes.includes(scope))) {
      throw new InvalidScopeError('Scope de rafraîchissement refusé.');
    }
    delete etat.refresh[hash];
    await ecrireJson(CHEMINS.jetons, etat);
    return this.#emettreJetons(client.client_id, nouveauxScopes, existant.resource);
  }

  async #emettreJetons(clientId, scopes, resource) {
    const accessToken = jetonOpaque();
    const refreshToken = jetonOpaque();
    const accessHash = hacher(accessToken);
    const refreshHash = hacher(refreshToken);
    const maintenant = maintenantSecondes();
    const etat = await lireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
    purgerJetons(etat, maintenant);
    etat.access[accessHash] = {
      clientId,
      scopes,
      resource,
      refreshHash,
      expiresAt: maintenant + DUREE_ACCES_SECONDES,
    };
    etat.refresh[refreshHash] = {
      clientId,
      scopes,
      resource,
      expiresAt: maintenant + DUREE_REFRESH_SECONDES,
    };
    await ecrireJson(CHEMINS.jetons, etat);
    return {
      access_token: accessToken,
      token_type: 'Bearer',
      expires_in: DUREE_ACCES_SECONDES,
      refresh_token: refreshToken,
      scope: scopes.join(' '),
    };
  }

  async verifyAccessToken(token) {
    const etat = await lireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
    const enregistrement = etat.access[hacher(token)];
    if (!enregistrement || enregistrement.expiresAt <= maintenantSecondes()) {
      throw new InvalidTokenError('Jeton d’accès invalide, révoqué ou expiré.');
    }
    return {
      token,
      clientId: enregistrement.clientId,
      scopes: enregistrement.scopes,
      expiresAt: enregistrement.expiresAt,
      resource: enregistrement.resource ? new URL(enregistrement.resource) : undefined,
    };
  }

  async revokeToken(client, request) {
    const etat = await lireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
    const hash = hacher(request.token);
    const access = etat.access[hash];
    if (access?.clientId === client.client_id) {
      delete etat.access[hash];
    }
    const refresh = etat.refresh[hash];
    if (refresh?.clientId === client.client_id) {
      delete etat.refresh[hash];
      for (const [accessHash, jeton] of Object.entries(etat.access)) {
        if (jeton.refreshHash === hash) delete etat.access[accessHash];
      }
    }
    await ecrireJson(CHEMINS.jetons, etat);
  }
}
