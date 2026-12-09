import 'dotenv/config';
import fs from 'node:fs/promises';
import cloudflared from 'cloudflared';
import { CHEMINS, ecrireJson } from './stockage.js';

const { Tunnel, bin, install } = cloudflared;
const port = process.env.PORT ?? '3000';
const urlLocale = `http://127.0.0.1:${port}`;
let tunnel;
let nettoyageEnCours = false;

async function nettoyer() {
  if (nettoyageEnCours) return;
  nettoyageEnCours = true;
  try {
    await fs.unlink(CHEMINS.tunnel);
  } catch (erreur) {
    if (erreur.code !== 'ENOENT') console.error('Impossible de retirer l’état du tunnel :', erreur.message);
  }
}

console.log('Préparation de cloudflared. Le tunnel reste sous votre contrôle avec Ctrl+C.');
await install(bin, {});
tunnel = Tunnel.quick(urlLocale);

tunnel.once('url', async (url) => {
  const publique = new URL(url);
  if (publique.protocol !== 'https:' || !publique.hostname.endsWith('.trycloudflare.com')) {
    console.error('URL de tunnel inattendue refusée.');
    tunnel.stop();
    return;
  }
  await ecrireJson(CHEMINS.tunnel, { url: publique.origin, host: publique.host });
  console.log('\n============================================================');
  console.log(`URL PUBLIQUE MCP : ${publique.origin}/mcp`);
  console.log('AVERTISSEMENT : ton serveur est joignable depuis Internet tant que ce tunnel tourne.');
  console.log('Utilise cette URL dans ChatGPT avec OAuth. Ctrl+C pour fermer le tunnel.');
  console.log('============================================================\n');
});

tunnel.on('error', async (erreur) => {
  console.error('Erreur cloudflared :', erreur.message);
  await nettoyer();
});

tunnel.on('exit', async (code, signal) => {
  await nettoyer();
  console.log(`Tunnel fermé (code=${code ?? 'aucun'}, signal=${signal ?? 'aucun'}). Le serveur n’est plus exposé par cette URL.`);
  process.exit(code ?? 0);
});

process.on('SIGINT', () => {
  console.log('\nFermeture manuelle du tunnel…');
  tunnel.stop();
});
process.on('SIGTERM', () => tunnel.stop());
