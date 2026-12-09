import 'dotenv/config';
import crypto from 'node:crypto';

const base = (process.env.TEST_BASE_URL ?? 'http://127.0.0.1:3000').replace(/\/$/, '');
const redirectUri = 'http://127.0.0.1:6276/oauth/callback';
const verifier = crypto.randomBytes(48).toString('base64url');
const challenge = crypto.createHash('sha256').update(verifier).digest('base64url');

async function reponseJson(url, options) {
  const reponse = await fetch(url, options);
  const texte = await reponse.text();
  let corps;
  try { corps = JSON.parse(texte); } catch { corps = texte; }
  return { reponse, corps };
}

const enregistrement = await reponseJson(`${base}/register`, {
  method: 'POST',
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify({
    redirect_uris: [redirectUri],
    token_endpoint_auth_method: 'none',
    grant_types: ['authorization_code', 'refresh_token'],
    response_types: ['code'],
    client_name: 'Test OAuth local ios-ia',
  }),
});
if (enregistrement.reponse.status !== 201) throw new Error(`DCR: ${JSON.stringify(enregistrement.corps)}`);
const clientId = enregistrement.corps.client_id;
console.log('DCR:', JSON.stringify({ statut: 201, client_public: !enregistrement.corps.client_secret }));

const params = new URLSearchParams({
  response_type: 'code',
  client_id: clientId,
  redirect_uri: redirectUri,
  code_challenge: challenge,
  code_challenge_method: 'S256',
  scope: 'mcp',
  state: 'test-oauth-reel',
  resource: `${base}/mcp`,
});
const page = await fetch(`${base}/authorize?${params}`);
console.log('Page authorize:', page.status);

const autorisation = await fetch(`${base}/authorize`, {
  method: 'POST',
  headers: { 'content-type': 'application/x-www-form-urlencoded' },
  body: new URLSearchParams({ ...Object.fromEntries(params), phrase: process.env.PHRASE_SECRETE }),
  redirect: 'manual',
});
const redirection = new URL(autorisation.headers.get('location'));
const code = redirection.searchParams.get('code');
console.log('Autorisation:', JSON.stringify({ statut: autorisation.status, code_recu: Boolean(code), state: redirection.searchParams.get('state') }));

const jetons = await reponseJson(`${base}/token`, {
  method: 'POST',
  headers: { 'content-type': 'application/x-www-form-urlencoded' },
  body: new URLSearchParams({
    grant_type: 'authorization_code',
    client_id: clientId,
    code,
    code_verifier: verifier,
    redirect_uri: redirectUri,
    resource: `${base}/mcp`,
  }),
});
if (!jetons.reponse.ok) throw new Error(`Token: ${JSON.stringify(jetons.corps)}`);
console.log('Jetons:', JSON.stringify({
  statut: jetons.reponse.status,
  type: jetons.corps.token_type,
  expires_in: jetons.corps.expires_in,
  refresh_recu: Boolean(jetons.corps.refresh_token),
  scope: jetons.corps.scope,
}));

const appel = await reponseJson(`${base}/mcp`, {
  method: 'POST',
  headers: {
    authorization: `Bearer ${jetons.corps.access_token}`,
    'content-type': 'application/json',
    accept: 'application/json, text/event-stream',
  },
  body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/list', params: {} }),
});
console.log('MCP avec OAuth:', appel.reponse.status, appel.corps);

const refresh = await reponseJson(`${base}/token`, {
  method: 'POST',
  headers: { 'content-type': 'application/x-www-form-urlencoded' },
  body: new URLSearchParams({
    grant_type: 'refresh_token',
    client_id: clientId,
    refresh_token: jetons.corps.refresh_token,
  }),
});
console.log('Refresh:', JSON.stringify({
  statut: refresh.reponse.status,
  expires_in: refresh.corps.expires_in,
  nouveau_refresh_recu: Boolean(refresh.corps.refresh_token),
}));

if (process.env.TEST_ECHECS === '1') {
  const statuts = [];
  for (let i = 0; i < 6; i += 1) {
    const refus = await fetch(`${base}/authorize`, {
      method: 'POST',
      headers: { 'content-type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ ...Object.fromEntries(params), phrase: 'mauvaise-phrase-de-test-volontaire' }),
    });
    statuts.push(refus.status);
  }
  console.log('Six mauvaises phrases:', JSON.stringify(statuts));
}

const mauvaiseDcr = await reponseJson(`${base}/register`, {
  method: 'POST',
  headers: { 'content-type': 'application/json' },
  body: JSON.stringify({ redirect_uris: ['https://example.com/callback'], token_endpoint_auth_method: 'none' }),
});
console.log('Redirection interdite:', mauvaiseDcr.reponse.status);
