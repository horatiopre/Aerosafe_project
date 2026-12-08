// Lot 5 — F02 et F03 : recherche, fiche de l'aéronef, période, tableau des observations.
import { creer, champVersIso, isoVersChamp } from "./outils.js";

const LIGNES_MAX = 500;   // au-delà, le tableau affiche les plus récentes et le dit

export function init(zones, ctx) {
  const { api, etat, fmt } = ctx;

  // --- Recherche -------------------------------------------------------------
  const champ = creer("input", { id: "recherche", type: "search", maxlength: "16", required: "",
    placeholder: "ex. 3c6444 ou AFR", autocomplete: "off" });
  const formulaire = creer("form", { classe: "ligne", role: "search" },
    creer("div", {}, creer("label", { for: "recherche", texte: "Identifiant ICAO24 ou indicatif" }), champ),
    creer("button", { classe: "btn", type: "submit", texte: "Rechercher" }));
  const messageRecherche = creer("p", { classe: "muted", "aria-live": "polite",
    texte: "Tape le début d'un identifiant ou d'un indicatif, ou clique sur un aéronef de la carte." });
  const liste = creer("ul", { classe: "resultats" });
  zones.recherche.replaceChildren(
    creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Rechercher un aéronef" })),
    formulaire, messageRecherche, liste);

  function afficherResultats(resultats) {
    liste.replaceChildren(...resultats.map(aeronef => {
      const bouton = creer("button", { type: "button" },
        creer("span", {}, creer("span", { classe: "code", texte: aeronef.icao24 }), " · " + (aeronef.callsign || "indicatif inconnu")),
        creer("span", { classe: "muted", texte: aeronef.observation_count + " obs." }));
      if (aeronef.icao24 === etat.get().icao24) bouton.setAttribute("aria-current", "true");
      bouton.addEventListener("click", () => etat.set({ icao24: aeronef.icao24, debut: null, fin: null }));
      return creer("li", {}, bouton);
    }));
  }

  let demandeRecherche = 0;
  formulaire.addEventListener("submit", async evenement => {
    evenement.preventDefault();
    const texte = champ.value.trim();
    if (!texte) { messageRecherche.textContent = "Saisis au moins un caractère."; return; }
    const numero = ++demandeRecherche;
    messageRecherche.textContent = "Recherche…";
    try {
      const reponse = await api.get("/aircraft/search", { q: texte });
      if (numero !== demandeRecherche) return;
      afficherResultats(reponse.results);
      messageRecherche.textContent = reponse.message || reponse.results.length + " aéronef(s) trouvé(s).";
    } catch (erreur) {
      if (numero !== demandeRecherche) return;
      liste.replaceChildren();
      messageRecherche.textContent = "Recherche impossible : " + erreur.message;
    }
  });

  // --- Fiche et période ------------------------------------------------------
  const contenuFiche = creer("div");
  const debut = creer("input", { id: "periode-debut", type: "datetime-local", step: "1" });
  const fin = creer("input", { id: "periode-fin", type: "datetime-local", step: "1" });
  const messagePeriode = creer("p", { classe: "muted", "aria-live": "polite" });
  const formulairePeriode = creer("form", { classe: "ligne", hidden: "" },
    creer("div", {}, creer("label", { for: "periode-debut", texte: "Début (UTC, inclus)" }), debut),
    creer("div", {}, creer("label", { for: "periode-fin", texte: "Fin (UTC, exclue)" }), fin),
    creer("button", { classe: "btn", type: "submit", texte: "Appliquer" }),
    creer("button", { classe: "btn btn-secondaire", type: "reset", texte: "Tout l'historique" }));
  zones.fiche.replaceChildren(
    creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Aéronef sélectionné" })),
    contenuFiche, formulairePeriode, messagePeriode);

  formulairePeriode.addEventListener("submit", evenement => {
    evenement.preventDefault();
    const d = champVersIso(debut.value), f = champVersIso(fin.value);
    if (d && f && d >= f) { messagePeriode.textContent = "Le début doit précéder la fin."; return; }
    messagePeriode.textContent = "";
    etat.set({ debut: d, fin: f });
  });
  formulairePeriode.addEventListener("reset", () => { messagePeriode.textContent = ""; etat.set({ debut: null, fin: null }); });

  async function afficherFiche() {
    const { icao24, debut: d, fin: f } = etat.get();
    debut.value = isoVersChamp(d); fin.value = isoVersChamp(f);
    for (const bouton of liste.querySelectorAll("button")) {
      const actif = bouton.querySelector(".code").textContent === icao24;
      if (actif) bouton.setAttribute("aria-current", "true"); else bouton.removeAttribute("aria-current");
    }
    if (!icao24) {
      formulairePeriode.hidden = true;
      contenuFiche.replaceChildren(creer("p", { classe: "muted", texte: "Aucun aéronef sélectionné." }));
      return;
    }
    try {
      const fiche = await api.get("/aircraft/" + icao24);
      if (etat.get().icao24 !== icao24) return;
      formulairePeriode.hidden = false;
      contenuFiche.replaceChildren(
        creer("p", { classe: "fiche-titre" }, creer("span", { classe: "code", texte: fiche.icao24 }),
          " · " + (fiche.callsign || "indicatif inconnu")),
        creer("p", { classe: "muted", texte: fiche.observation_count + " observation(s), du " + fmt.date(fiche.first_seen)
          + " au " + fmt.date(fiche.last_seen) + "." }));
    } catch (erreur) {
      formulairePeriode.hidden = true;
      contenuFiche.replaceChildren(creer("p", { classe: "note note-attention", texte: erreur.message }));
    }
  }

  // --- Tableau des observations ---------------------------------------------
  const messageObservations = creer("p", { classe: "muted", "aria-live": "polite" });
  const corpsTableau = creer("tbody");
  const tableau = creer("div", { classe: "tableau-zone", hidden: "", tabindex: "0" },
    creer("table", {},
      creer("thead", {}, creer("tr", {}, ...["Dernier contact", "Heure de position", "Latitude", "Longitude", "Altitude", "Vitesse", "Route", "Indicatif"]
        .map(titre => creer("th", { scope: "col", texte: titre })))),
      corpsTableau));
  zones.observations.replaceChildren(
    creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Observations" })), messageObservations, tableau);

  const cellule = texte => creer("td", texte === fmt.absent ? { texte, classe: "absent" } : { texte });

  let demandeObservations = 0;
  async function afficherObservations() {
    const { icao24, debut: d, fin: f } = etat.get();
    const numero = ++demandeObservations;
    if (!icao24) {
      tableau.hidden = true;
      messageObservations.textContent = "Sélectionne un aéronef pour lister ses observations.";
      return;
    }
    messageObservations.textContent = "Chargement des observations…";
    try {
      const reponse = await api.get("/aircraft/" + icao24 + "/observations", { start: d, end: f });
      if (numero !== demandeObservations) return;
      const toutes = reponse.observations;
      const lignes = toutes.slice(-LIGNES_MAX).reverse();     // les plus récentes en premier
      corpsTableau.replaceChildren(...lignes.map(o => creer("tr", {},
        cellule(fmt.date(o.last_contact)),
        cellule(o.position_time ? fmt.heure(o.position_time) : fmt.absent),
        cellule(fmt.mesure(o.latitude_deg, "°", 4)), cellule(fmt.mesure(o.longitude_deg, "°", 4)),
        cellule(fmt.mesure(o.baro_altitude_m, "m")), cellule(fmt.mesure(o.velocity_mps, "m/s", 1)),
        cellule(fmt.mesure(o.true_track_deg, "°", 1)), cellule(o.callsign || fmt.absent))));
      tableau.hidden = !toutes.length;
      messageObservations.textContent = reponse.message
        || toutes.length + " observation(s)" + (toutes.length > LIGNES_MAX ? ", les " + LIGNES_MAX + " plus récentes sont affichées." : ", de la plus récente à la plus ancienne.");
    } catch (erreur) {
      if (numero !== demandeObservations) return;
      tableau.hidden = true;
      messageObservations.textContent = "Observations indisponibles : " + erreur.message;
    }
  }

  etat.on(["source"], () => { liste.replaceChildren(); champ.value = ""; messageRecherche.textContent = "Source changée : relance une recherche."; });
  etat.on(["icao24", "debut", "fin", "source"], () => { afficherFiche(); afficherObservations(); });
  afficherFiche(); afficherObservations();
  return { afficher() {} };
}
