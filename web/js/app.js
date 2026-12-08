// Lot 5 — Point d'entrée de l'interface : session, navigation, état des données,
// et assemblage des modules des lots 4 (carte) et 6 (graphiques, détail d'alerte).
import { api, session } from "./api.js";
import { etat } from "./etat.js";
import { creer, fmt } from "./outils.js";
import * as connexion from "./connexion.js";
import * as recherche from "./recherche.js";
import * as supervision from "./supervision.js";
import * as regles from "./regles.js";

const element = id => document.getElementById(id);
const vueConnexion = element("vue-connexion"), application = element("application");
const selectSource = element("source"), badge = element("etat-donnees"), messageGlobal = element("message-global");
const VUES = ["exploration", "supervision", "regles"];
const BADGES = {
  direct: ["En direct", "badge badge-direct"], local: ["Données enregistrées", "badge"],
  demonstration: ["Démonstration", "badge badge-demo"], vide: ["Aucune donnée", "badge badge-alerte"],
};

let modules = {};          // vue -> liste des modules à prévenir quand la vue s'affiche
let detailAlerte = null;   // module du lot 6, chargé à la connexion
let vueCourante = null;
let minuterie = null;

function montrer(vue) {
  if (vueCourante && vueCourante !== vue) for (const module of modules[vueCourante] || []) module.masquer?.();
  vueCourante = vue;
  for (const nom of VUES) element("vue-" + nom).hidden = nom !== vue;
  for (const onglet of document.querySelectorAll(".onglet")) {
    if (onglet.dataset.vue === vue) onglet.setAttribute("aria-current", "page"); else onglet.removeAttribute("aria-current");
  }
  for (const module of modules[vue] || []) module.afficher?.();
}

// Fonctions offertes aux modules pour passer d'un écran à l'autre sans se connaître.
const ctx = {
  api, etat, fmt,
  voirAeronef(icao24) {
    etat.set({ icao24, debut: null, fin: null });
    montrer("exploration");
    element("zone-carte").scrollIntoView({ behavior: "smooth" });
  },
  ouvrirAlerte(identifiant) {
    const zone = element("zone-detail");
    montrer("supervision");
    zone.hidden = false;
    const fermer = creer("button", { classe: "btn btn-secondaire", type: "button", texte: "Fermer" });
    fermer.addEventListener("click", () => { zone.hidden = true; });
    const contenu = creer("div");
    zone.replaceChildren(creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Détail de l'alerte" }),
      creer("div", { classe: "panneau-actions" }, fermer)), contenu);
    if (detailAlerte) detailAlerte.afficher(contenu, identifiant, ctx);
    else contenu.append(creer("p", { classe: "note", texte: "Le module de détail des alertes (lot 6) n'est pas encore livré." }));
    zone.scrollIntoView({ behavior: "smooth" });
  },
};

// Charge un module d'un autre lot. S'il n'est pas encore livré, l'interface reste
// utilisable et le dit à sa place : les lots peuvent être fusionnés dans n'importe quel ordre.
async function chargerModule(fichier, zone, lot) {
  try {
    return await import("./" + fichier);
  } catch (erreur) {
    console.warn("Module " + fichier + " indisponible", erreur);
    if (zone) zone.replaceChildren(creer("p", { classe: "note", texte: "Ce module (" + lot + ") n'est pas encore livré." }));
    return null;
  }
}

async function actualiserEtat() {
  try {
    const s = await api.get("/status");
    const [libelle, classe] = BADGES[s.mode] || [s.mode, "badge"];
    badge.textContent = libelle + (s.mode === "local" && s.data_age_s !== null ? " · collecte il y a " + fmt.duree(s.data_age_s) : "");
    badge.className = classe;
    badge.title = s.message + (s.last_contact ? " Dernier contact : " + fmt.date(s.last_contact) + "." : "");
    messageGlobal.hidden = true;
    return s;
  } catch (erreur) {
    if (erreur.statut === 401) return null;
    badge.textContent = "Service indisponible"; badge.className = "badge badge-alerte"; badge.title = erreur.message;
    messageGlobal.textContent = erreur.message; messageGlobal.hidden = false;
    return null;
  }
}

async function demarrer(compte) {
  vueConnexion.hidden = true;
  application.hidden = false;
  element("profil").textContent = compte.username + " · " + (compte.role === "superviseur" ? "Superviseur" : "Utilisateur");
  const superviseur = compte.role === "superviseur";
  // Masquer un onglet n'est qu'un confort : c'est l'API qui refuse (403) les fonctions réservées.
  for (const onglet of document.querySelectorAll('.onglet[data-role="superviseur"]')) onglet.hidden = !superviseur;

  // S'il n'y a pas encore de données OpenSky, on ouvre sur le jeu de démonstration.
  const s = await actualiserEtat();
  if (s && s.mode === "vide" && s.observations_by_source.synthetic > 0) {
    etat.set({ source: "synthetic" });
    await actualiserEtat();
  }
  selectSource.value = etat.get().source;

  modules = { exploration: [], supervision: [], regles: [] };
  modules.exploration.push(recherche.init({ recherche: element("zone-recherche"), fiche: element("zone-fiche"),
    observations: element("zone-observations") }, ctx));
  const [carte, graphiques, detail] = await Promise.all([
    chargerModule("carte.js", element("zone-carte"), "lot 4, carte"),
    chargerModule("graphiques.js", element("zone-graphiques"), "lot 6, graphiques"),
    chargerModule("detail_alerte.js", null, "lot 6"),
  ]);
  detailAlerte = detail;
  if (superviseur) {
    modules.supervision.push(supervision.init({ synthese: element("zone-synthese"), alertes: element("zone-alertes"),
      detail: element("zone-detail") }, ctx));
    modules.regles.push(regles.init(element("zone-regles"), ctx));
  }
  montrer("exploration");     // la carte a besoin d'une zone visible pour se dimensionner
  if (carte) modules.exploration.push(carte.init(element("zone-carte"), ctx));
  if (graphiques) modules.exploration.push(graphiques.init(element("zone-graphiques"), ctx));
  montrer("exploration");

  clearInterval(minuterie);
  minuterie = setInterval(actualiserEtat, 30000);
}

function deconnecter(message) {
  session.effacer();
  clearInterval(minuterie);
  // Recharger la page vide toute donnée gardée en mémoire par les modules.
  if (!application.hidden) { sessionStorage.setItem("aerosafe.message", message || ""); location.reload(); return; }
  vueConnexion.hidden = false;
}

// --- Démarrage ---------------------------------------------------------------
element("navigation").addEventListener("click", evenement => {
  const onglet = evenement.target.closest(".onglet");
  if (onglet) montrer(onglet.dataset.vue);
});
selectSource.addEventListener("change", () => {
  etat.set({ source: selectSource.value, icao24: null, debut: null, fin: null });
  actualiserEtat();
});
element("deconnexion").addEventListener("click", () => deconnecter(""));
session.surExpiration(() => deconnecter("Ta session a expiré. Reconnecte-toi."));
connexion.init(demarrer);

const messageRetour = sessionStorage.getItem("aerosafe.message");
sessionStorage.removeItem("aerosafe.message");
if (messageRetour) { element("erreur-connexion").textContent = messageRetour; element("erreur-connexion").hidden = false; }

const compte = session.lire();
if (compte?.access_token) {
  // Le jeton gardé dans l'onglet est-il encore valable ?
  api.get("/auth/me").then(moi => demarrer({ ...compte, ...moi }), () => { session.effacer(); vueConnexion.hidden = false; });
} else {
  vueConnexion.hidden = false;
}
