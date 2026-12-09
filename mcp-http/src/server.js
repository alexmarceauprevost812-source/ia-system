import 'dotenv/config';
import crypto from 'node:crypto';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import express from 'express';
import { z } from 'zod';
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { mcpAuthRouter } from '@modelcontextprotocol/sdk/server/auth/router.js';
import { FournisseurOAuthLocal } from './oauth.js';
import { CHEMINS } from './stockage.js';

const RACINE = process.cwd();
const PARTAGE = path.resolve(RACINE, 'partage');
const JOURNAL = path.resolve(RACINE, 'logs', 'mcp.log');
const JETON_MCP = process.env.JETON_MCP ?? '';
const PHRASE_SECRETE = process.env.PHRASE_SECRETE ?? '';
const HOTE = process.env.HOTE ?? '127.0.0.1';
const PORT = Number.parseInt(process.env.PORT ?? '3000', 10);
const OLLAMA_URL = process.env.OLLAMA_URL ?? 'http://127.0.0.1:11434';
const OLLAMA_MODELE = process.env.OLLAMA_MODELE ?? 'llama3.2';
const OLLAMA_DELAI_MS = Number.parseInt(process.env.OLLAMA_DELAI_MS ?? '120000', 10);

if (JETON_MCP.length < 32) {
  console.error('JETON_MCP absent ou trop court : définissez au moins 32 caractères dans .env.');
  process.exit(1);
}
if (PHRASE_SECRETE.length < 20) {
  console.error('PHRASE_SECRETE absente ou trop courte : définissez au moins 20 caractères dans .env.');
  process.exit(1);
}
if (!Number.isInteger(PORT) || PORT < 1 || PORT > 65535) {
  console.error('PORT invalide dans .env.');
  process.exit(1);
}

await fs.mkdir(path.dirname(JOURNAL), { recursive: true });
const hotesAutorises = [`127.0.0.1:${PORT}`, `localhost:${PORT}`];
let hoteTunnel = '';
const limiteRequetes = new Map();

async function actualiserTunnel() {
  try {
    const donnees = JSON.parse(await fs.readFile(CHEMINS.tunnel, 'utf8'));
    const url = new URL(donnees.url);
    if (url.protocol !== 'https:' || !url.hostname.endsWith('.trycloudflare.com') || url.host !== donnees.host) {
      throw new Error('État du tunnel invalide.');
    }
    if (hoteTunnel !== donnees.host) {
      if (hoteTunnel) hotesAutorises.splice(hotesAutorises.indexOf(hoteTunnel), 1);
      hoteTunnel = donnees.host;
      hotesAutorises.push(hoteTunnel);
      console.log(`Hôte du tunnel autorisé : ${hoteTunnel}`);
    }
  } catch (erreur) {
    if (erreur.code !== 'ENOENT') {
      if (hoteTunnel) hotesAutorises.splice(hotesAutorises.indexOf(hoteTunnel), 1);
      hoteTunnel = '';
    }
  }
}

function ipCliente(requete) {
  if (hoteTunnel && requete.get('host') === hoteTunnel) {
    return requete.get('cf-connecting-ip')
      ?? requete.get('x-forwarded-for')?.split(',')[0].trim()
      ?? requete.socket.remoteAddress
      ?? 'inconnue';
  }
  return requete.socket.remoteAddress ?? 'inconnue';
}

async function journaliser(outil, statut, ip, detail = '') {
  const ligne = {
    date: new Date().toISOString(),
    ip,
    outil,
    statut,
    ...(detail ? { detail } : {}),
  };
  try {
    await fs.appendFile(JOURNAL, `${JSON.stringify(ligne)}\n`, 'utf8');
  } catch (erreur) {
    console.error('Impossible d’écrire le journal MCP :', erreur.message);
  }
}

function messageErreur(erreur) {
  return erreur instanceof Error ? erreur.message : 'Erreur inconnue.';
}

function reponseTexte(donnees) {
  return { content: [{ type: 'text', text: JSON.stringify(donnees, null, 2) }] };
}

async function executerOutil(nom, action, ip) {
  try {
    const resultat = await action();
    await journaliser(nom, 'succes', ip);
    return reponseTexte(resultat);
  } catch (erreur) {
    const message = messageErreur(erreur);
    await journaliser(nom, 'erreur', ip, message);
    return { content: [{ type: 'text', text: message }], isError: true };
  }
}

function estDansPartage(chemin, racineReelle) {
  return chemin === racineReelle || chemin.startsWith(`${racineReelle}${path.sep}`);
}

async function resoudreDossierPartage(chemin = '.') {
  if (path.isAbsolute(chemin)) throw new Error('Le chemin doit être relatif au dossier partage/.');
  let racineReelle;
  try {
    racineReelle = await fs.realpath(PARTAGE);
  } catch {
    throw new Error('Le dossier partage/ est absent ou inaccessible.');
  }
  const candidat = path.resolve(racineReelle, chemin);
  if (!estDansPartage(candidat, racineReelle)) {
    throw new Error('Accès refusé : le chemin sort du dossier partage/.');
  }
  let reel;
  try {
    reel = await fs.realpath(candidat);
  } catch {
    throw new Error('Le dossier demandé est absent ou inaccessible.');
  }
  if (!estDansPartage(reel, racineReelle)) {
    throw new Error('Accès refusé : le lien sort du dossier partage/.');
  }
  const statistiques = await fs.stat(reel);
  if (!statistiques.isDirectory()) throw new Error('Le chemin demandé n’est pas un dossier.');
  return reel;
}

async function infosSysteme() {
  const disque = await fs.statfs(path.parse(RACINE).root);
  return {
    os: { type: os.type(), plateforme: os.platform(), version: os.release(), architecture: os.arch() },
    memoire: { totale_octets: os.totalmem(), disponible_octets: os.freemem() },
    disque: { total_octets: disque.bsize * disque.blocks, disponible_octets: disque.bsize * disque.bavail },
  };
}

async function listerDossier(chemin) {
  const dossier = await resoudreDossierPartage(chemin);
  const elements = await fs.readdir(dossier, { withFileTypes: true });
  return {
    dossier: chemin || '.',
    elements: elements.map((element) => ({
      nom: element.name,
      type: element.isDirectory() ? 'dossier' : element.isFile() ? 'fichier' : element.isSymbolicLink() ? 'lien' : 'autre',
    })).sort((a, b) => a.nom.localeCompare(b.nom)),
  };
}

async function demanderOllama(texte) {
  let reponse;
  try {
    reponse = await fetch(new URL('/api/generate', OLLAMA_URL), {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ model: OLLAMA_MODELE, prompt: texte, stream: false }),
      signal: AbortSignal.timeout(OLLAMA_DELAI_MS),
    });
  } catch (erreur) {
    if (erreur.name === 'TimeoutError' || erreur.name === 'AbortError') {
      throw new Error(`Ollama n’a pas répondu dans le délai de ${OLLAMA_DELAI_MS} ms.`);
    }
    throw new Error('Ollama est éteint ou injoignable sur l’adresse locale configurée.');
  }
  if (!reponse.ok) {
    throw new Error(`Ollama a renvoyé une erreur HTTP ${reponse.status}. Vérifiez que le modèle « ${OLLAMA_MODELE} » est installé.`);
  }
  const donnees = await reponse.json();
  if (typeof donnees.response !== 'string') throw new Error('La réponse d’Ollama ne contient pas de texte exploitable.');
  return { modele: OLLAMA_MODELE, reponse: donnees.response };
}

function ipDepuisContexte(contexte) {
  return typeof contexte?.authInfo?.extra?.ip === 'string' ? contexte.authInfo.extra.ip : 'inconnue';
}

function creerServeurMcp() {
  const serveur = new McpServer({ name: 'ios-ia-phase-2', version: '2.0.0' });
  serveur.registerTool(
    'infos_systeme',
    {
      description: 'Affiche uniquement l’OS, la mémoire et l’espace disque, sans donnée personnelle.',
      inputSchema: {},
      annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false },
    },
    async (_arguments, contexte) => executerOutil('infos_systeme', infosSysteme, ipDepuisContexte(contexte)),
  );
  serveur.registerTool(
    'lister_dossier',
    {
      description: 'Liste un dossier situé exclusivement dans ios-ia/partage/. Le chemin est relatif à partage/.',
      inputSchema: { chemin: z.string().min(1).max(500).default('.').describe('Chemin relatif dans partage/ ; « . » par défaut.') },
      annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false },
    },
    async ({ chemin }, contexte) => executerOutil('lister_dossier', () => listerDossier(chemin), ipDepuisContexte(contexte)),
  );
  serveur.registerTool(
    'demander_ollama',
    {
      description: 'Envoie un texte au modèle Ollama local configuré et renvoie sa réponse.',
      inputSchema: { texte: z.string().min(1).max(32000).describe('Texte à envoyer au modèle Ollama local.') },
      annotations: { readOnlyHint: true, destructiveHint: false, openWorldHint: false },
    },
    async ({ texte }, contexte) => executerOutil('demander_ollama', () => demanderOllama(texte), ipDepuisContexte(contexte)),
  );
  return serveur;
}

function jetonLocalValide(jeton) {
  const recu = Buffer.from(jeton);
  const attendu = Buffer.from(JETON_MCP);
  return recu.length === attendu.length && crypto.timingSafeEqual(recu, attendu);
}

const fournisseurOAuth = new FournisseurOAuthLocal(PHRASE_SECRETE, ipCliente);
const app = express();
app.disable('x-powered-by');

app.use(async (requete, reponse, suivant) => {
  await actualiserTunnel();
  if (!hotesAutorises.includes(requete.get('host'))) {
    reponse.status(403).json({ erreur: 'En-tête Host refusé par la protection DNS rebinding.' });
    return;
  }
  const ip = ipCliente(requete);
  const maintenant = Date.now();
  let compteur = limiteRequetes.get(ip);
  if (!compteur || maintenant - compteur.debut >= 60000) {
    compteur = { debut: maintenant, nombre: 0 };
    limiteRequetes.set(ip, compteur);
  }
  compteur.nombre += 1;
  if (compteur.nombre > 60) {
    reponse.set('Retry-After', String(Math.ceil((compteur.debut + 60000 - maintenant) / 1000)));
    reponse.status(429).json({ erreur: 'Limite de 60 requêtes par minute et par IP dépassée.' });
    return;
  }
  requete.ipLocaleSecurisee = ip;
  suivant();
});

function urlDeBase(requete) {
  const scheme = hoteTunnel && requete.get('host') === hoteTunnel ? 'https' : 'http';
  return new URL(`${scheme}://${requete.get('host')}`);
}

app.get('/.well-known/oauth-protected-resource', (requete, reponse) => {
  const base = urlDeBase(requete);
  reponse.set('Cache-Control', 'no-store').json({
    resource: new URL('/mcp', base).href,
    authorization_servers: [base.href],
    bearer_methods_supported: ['header'],
    scopes_supported: ['mcp'],
    resource_name: 'ios-ia MCP local',
  });
});

app.use(async (requete, reponse, suivant) => {
  const routesOAuth = new Set(['/authorize', '/token', '/register', '/revoke']);
  const routeDemandee = requete.path;
  if (routesOAuth.has(routeDemandee)) {
    reponse.on('finish', () => {
      void journaliser(
        `oauth${routeDemandee}`,
        reponse.statusCode < 400 ? 'succes' : 'erreur',
        requete.ipLocaleSecurisee ?? ipCliente(requete),
        `HTTP ${reponse.statusCode}`,
      );
    });
  }
  const base = urlDeBase(requete);
  const routeur = mcpAuthRouter({
    provider: fournisseurOAuth,
    issuerUrl: base,
    baseUrl: base,
    resourceServerUrl: new URL('/mcp', base),
    resourceName: 'ios-ia MCP local',
    scopesSupported: ['mcp'],
    authorizationOptions: { rateLimit: false },
    tokenOptions: { rateLimit: false },
    clientRegistrationOptions: { rateLimit: false },
    revocationOptions: { rateLimit: false },
  });
  routeur(requete, reponse, suivant);
});

app.use('/mcp', async (requete, reponse, suivant) => {
  const correspondance = /^Bearer ([^\s]+)$/.exec(requete.get('authorization') ?? '');
  let authInfo;
  const viaTunnel = hoteTunnel && requete.get('host') === hoteTunnel;
  if (correspondance && !viaTunnel && jetonLocalValide(correspondance[1])) {
    authInfo = { token: correspondance[1], clientId: 'mcp-inspector-local', scopes: ['mcp'] };
  } else if (correspondance) {
    try {
      authInfo = await fournisseurOAuth.verifyAccessToken(correspondance[1]);
    } catch {
      authInfo = undefined;
    }
  }
  if (!authInfo) {
    const base = urlDeBase(requete);
    await journaliser('authentification', 'erreur', requete.ipLocaleSecurisee ?? ipCliente(requete), 'jeton manquant, invalide, expiré ou révoqué');
    reponse.set('WWW-Authenticate', `Bearer resource_metadata="${new URL('/.well-known/oauth-protected-resource', base).href}"`);
    reponse.status(401).json({ erreur: 'Authentification Bearer locale ou OAuth requise.' });
    return;
  }
  requete.auth = {
    ...authInfo,
    extra: { ...authInfo.extra, ip: requete.ipLocaleSecurisee ?? ipCliente(requete) },
  };
  suivant();
});
app.use(express.json({ limit: '100kb' }));

app.all('/mcp', async (requete, reponse) => {
  const serveurMcp = creerServeurMcp();
  const transport = new StreamableHTTPServerTransport({
    sessionIdGenerator: undefined,
    allowedHosts: hotesAutorises,
    enableDnsRebindingProtection: true,
  });
  transport.onerror = (erreur) => console.error('Erreur de transport MCP :', messageErreur(erreur));
  serveurMcp.onerror = (erreur) => console.error('Erreur du serveur MCP :', messageErreur(erreur));
  reponse.on('close', () => {
    void transport.close();
    void serveurMcp.close();
  });
  try {
    await serveurMcp.connect(transport);
    await transport.handleRequest(requete, reponse, requete.body);
  } catch (erreur) {
    console.error('Erreur de traitement MCP :', messageErreur(erreur));
    if (!reponse.headersSent) reponse.status(500).json({ erreur: 'Erreur interne du transport MCP.' });
  }
});

app.use((erreur, requete, reponse, suivant) => {
  if (erreur instanceof SyntaxError && 'body' in erreur) {
    reponse.status(400).json({ erreur: 'Corps JSON invalide.' });
    return;
  }
  suivant(erreur);
});

const serveurHttp = app.listen(PORT, HOTE, () => {
  console.log(`Serveur MCP ios-ia prêt sur http://${HOTE}:${PORT}/mcp`);
  console.log('Bearer local et OAuth 2.1 + PKCE actifs ; trois outils en lecture seule.');
  console.log('Aucun tunnel ne démarre automatiquement. Utilisez npm run mcp:tunnel dans un second terminal.');
});

function arreter() {
  serveurHttp.close(() => process.exit(0));
}
process.on('SIGINT', arreter);
process.on('SIGTERM', arreter);
