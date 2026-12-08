// Lot 5 — Seul point de passage entre l'interface et l'API.
// Il ajoute le préfixe /api, le jeton et la source courante, et transforme toute
// réponse d'erreur en Error dont le message est lisible par l'utilisateur.
import { etat } from "./etat.js";

const CLE = "aerosafe.session";
let surExpiration = () => {};

export const session = {
  // sessionStorage : le jeton disparaît à la fermeture de l'onglet.
  lire() { try { return JSON.parse(sessionStorage.getItem(CLE)); } catch { return null; } },
  ecrire(valeur) { sessionStorage.setItem(CLE, JSON.stringify(valeur)); },
  effacer() { sessionStorage.removeItem(CLE); },
  surExpiration(fonction) { surExpiration = fonction; },
};

function messageErreur(statut, corps) {
  const detail = corps && corps.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {       // erreurs de validation de FastAPI
    return detail.map(e => (e.loc ? e.loc.at(-1) + " : " : "") + e.msg).join(" ; ");
  }
  if (statut === 503) return "La base de données ne répond pas.";
  return "Erreur " + statut + ".";
}

async function appeler(methode, chemin, { params = {}, json, formulaire, avecSource = true } = {}) {
  const requete = new URLSearchParams();
  if (avecSource && !("source" in params)) requete.set("source", etat.get().source);
  for (const [nom, valeur] of Object.entries(params)) {
    if (valeur !== null && valeur !== undefined && valeur !== "") requete.set(nom, valeur);
  }
  const entetes = {};
  const jeton = session.lire()?.access_token;
  if (jeton) entetes.Authorization = "Bearer " + jeton;
  let corps;
  if (json !== undefined) { entetes["Content-Type"] = "application/json"; corps = JSON.stringify(json); }
  if (formulaire) corps = new URLSearchParams(formulaire);

  let reponse;
  try {
    reponse = await fetch("/api" + chemin + (requete.size ? "?" + requete : ""), { method: methode, headers: entetes, body: corps });
  } catch {
    throw new Error("Le serveur AeroSafe ne répond pas. Vérifie qu'il est lancé.");
  }
  let donnees = null;
  try { donnees = await reponse.json(); } catch { /* réponse sans JSON */ }
  if (!reponse.ok) {
    const erreur = new Error(messageErreur(reponse.status, donnees));
    erreur.statut = reponse.status;
    // Jeton expiré ou invalide en cours d'utilisation : retour à l'écran de connexion.
    if (reponse.status === 401 && jeton) surExpiration();
    throw erreur;
  }
  return donnees;
}

export const api = {
  get: (chemin, params) => appeler("GET", chemin, { params }),
  patch: (chemin, json) => appeler("PATCH", chemin, { json, avecSource: false }),
  post: (chemin, params) => appeler("POST", chemin, { params }),
  connexion: (identifiant, motDePasse) => appeler("POST", "/auth/login",
    { formulaire: { username: identifiant, password: motDePasse }, avecSource: false }),
};
