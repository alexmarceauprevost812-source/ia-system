import { CHEMINS, ETAT_JETONS_VIDE, ecrireJson, lireJson } from './stockage.js';

const etat = await lireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
const nombreAcces = Object.keys(etat.access).length;
const nombreRefresh = Object.keys(etat.refresh).length;
await ecrireJson(CHEMINS.jetons, ETAT_JETONS_VIDE);
console.log(`Révocation terminée : ${nombreAcces} jeton(s) d’accès et ${nombreRefresh} jeton(s) de rafraîchissement supprimés.`);
