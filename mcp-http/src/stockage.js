import fs from 'node:fs/promises';
import path from 'node:path';

export const CHEMINS = {
  clients: path.resolve(process.cwd(), 'data', 'oauth-clients.json'),
  jetons: path.resolve(process.cwd(), 'data', 'oauth-tokens.json'),
  tunnel: path.resolve(process.cwd(), 'data', 'tunnel.json'),
};

export const ETAT_JETONS_VIDE = Object.freeze({ access: {}, refresh: {} });

export async function lireJson(chemin, valeurDefaut) {
  try {
    return JSON.parse(await fs.readFile(chemin, 'utf8'));
  } catch (erreur) {
    if (erreur.code === 'ENOENT') return structuredClone(valeurDefaut);
    throw erreur;
  }
}

export async function ecrireJson(chemin, donnees) {
  await fs.mkdir(path.dirname(chemin), { recursive: true, mode: 0o700 });
  const temporaire = `${chemin}.${process.pid}.${Date.now()}.tmp`;
  await fs.writeFile(temporaire, `${JSON.stringify(donnees, null, 2)}\n`, {
    encoding: 'utf8',
    mode: 0o600,
  });
  await fs.rename(temporaire, chemin);
}
