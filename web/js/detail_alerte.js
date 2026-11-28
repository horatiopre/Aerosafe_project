// Lot 6 — Détail d'une alerte (Adam Verley).
//
// Explique une alerte au Superviseur : quelle règle, quelle version, quelle valeur
// observée face à quel seuil, et quelles observations ont servi au calcul.
function creer(balise, attributs = {}, ...enfants) {
  const element = document.createElement(balise);
  for (const [nom, valeur] of Object.entries(attributs)) {
    if (nom === "texte") element.textContent = valeur;
    else if (nom === "classe") element.className = valeur;
    else element.setAttribute(nom, valeur);
  }
  element.append(...enfants);
  return element;
}

const PARAMETRES = {
  fenetre_max_s: "Fenêtre de suivi (s)",
  intervalle_max_s: "Intervalle maximal entre deux mesures (s)",
  vitesse_min_mps: "Vitesse minimale pour comparer les routes (m/s)",
};

// Affiche l'alerte `identifiant` dans `conteneur`. `ctx.voirAeronef` ouvre la carte.
export async function afficher(conteneur, identifiant, ctx) {
  const { api, fmt } = ctx;
  conteneur.replaceChildren(creer("p", { classe: "muted", texte: "Chargement de l’alerte…" }));
  let alerte;
  try {
    alerte = await api.get("/alerts/" + identifiant);
  } catch (erreur) {
    conteneur.replaceChildren(creer("p", { classe: "note note-attention", texte: "Alerte indisponible : " + erreur.message }));
    return;
  }

  const depassement = alerte.observed_value !== null && alerte.threshold
    ? " (" + (alerte.observed_value / alerte.threshold).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) + " fois le seuil)" : "";
  const faits = creer("dl", { classe: "faits" });
  const ajouter = (terme, valeur) => faits.append(creer("div", {}, creer("dt", { texte: terme }), creer("dd", { texte: valeur })));
  ajouter("Aéronef", (alerte.callsign || "Sans indicatif") + " · " + alerte.icao24);
  ajouter("Déclenchée le", fmt.date(alerte.triggered_at));
  ajouter("Valeur observée", fmt.mesure(alerte.observed_value, alerte.unit, 1) + depassement);
  ajouter("Seuil appliqué", fmt.mesure(alerte.threshold, alerte.unit, 1) + " · version " + alerte.rule_version + " de la règle");
  for (const [cle, valeur] of Object.entries(alerte.rule_parameters || {})) ajouter(PARAMETRES[cle] || cle, String(valeur));
  if (alerte.current_version !== alerte.rule_version) {
    ajouter("Seuil actuel", fmt.mesure(alerte.current_threshold, alerte.unit, 1) + " · version " + alerte.current_version
      + " (modifié depuis cette alerte)");
  }

  const lignes = creer("tbody");
  for (const o of alerte.source_observations) {
    lignes.append(creer("tr", {},
      creer("td", { texte: o.position_time ? fmt.heure(o.position_time) : "Non disponible" }),
      creer("td", { texte: fmt.heure(o.last_contact) }),
      creer("td", { texte: fmt.mesure(o.baro_altitude_m, "m") }),
      creer("td", { texte: fmt.mesure(o.velocity_mps, "m/s", 1) }),
      creer("td", { texte: fmt.mesure(o.true_track_deg, "°", 1) })));
  }
  const tableau = creer("div", { classe: "tableau-zone" }, creer("table", {},
    creer("caption", { texte: "Observations à l’origine du calcul (heures UTC)" }),
    creer("thead", {}, creer("tr", {}, ...["Position", "Contact", "Altitude", "Vitesse", "Route"].map(t => creer("th", { texte: t })))),
    lignes));

  const voir = creer("button", { type: "button", classe: "btn", texte: "Voir l’aéronef sur la carte" });
  voir.addEventListener("click", () => ctx.voirAeronef(alerte.icao24));

  conteneur.replaceChildren(
    creer("p", { classe: "detail-entete" },
      creer("span", { classe: "badge badge-alerte", texte: "⚠ " + alerte.rule_code }),
      creer("strong", { texte: " " + alerte.rule_name })),
    creer("p", { classe: "muted", texte: alerte.rule_description }),
    creer("p", { classe: "note", texte: alerte.message }),
    faits, tableau, voir);
}
