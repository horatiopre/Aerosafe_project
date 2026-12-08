// Lot 5 — F07 : synthèse de supervision et liste filtrée des alertes (Superviseur).
// Le détail d'une alerte est affiché par le module detail_alerte.js du lot 6.
import { creer, champVersIso } from "./outils.js";

const PAGE = 25;
const NOMS = { R1: "Contact perdu", R2: "Position ancienne", R3: "Variation d'altitude",
  R4: "Variation de vitesse", R5: "Changement de direction" };

export function init(zones, ctx) {
  const { api, etat, fmt } = ctx;

  // --- Synthèse --------------------------------------------------------------
  const synthese = creer("div");
  zones.synthese.replaceChildren(creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Synthèse" })), synthese);

  function tuile(titre, valeur, detail) {
    return creer("div", { classe: "tuile" }, creer("span", { classe: "tuile-titre", texte: titre }),
      creer("strong", { texte: valeur }), creer("span", { classe: "muted", texte: detail }));
  }

  async function chargerSynthese() {
    let s;
    try { s = await api.get("/dashboard"); }
    catch (erreur) { synthese.replaceChildren(creer("p", { classe: "note note-attention", texte: "Synthèse indisponible : " + erreur.message })); return; }
    const maximum = Math.max(1, ...Object.values(s.alerts_by_rule));
    const barres = creer("div", { classe: "barres" });
    for (const [code, nombre] of Object.entries(s.alerts_by_rule)) {
      const trait = creer("i"); trait.style.width = (100 * nombre / maximum) + "%";
      barres.append(creer("span", {}, creer("span", { classe: "code", texte: code }), " " + (NOMS[code] || "")),
        creer("div", { classe: "barre", title: nombre + " alerte(s)" }, trait), creer("strong", { texte: String(nombre) }));
    }
    const concernes = creer("ul", { classe: "resultats" }, ...s.top_aircraft.map(a => {
      const bouton = creer("button", { type: "button", title: "Filtrer les alertes sur cet aéronef" },
        creer("span", {}, creer("span", { classe: "code", texte: a.icao24 }), " · " + (a.callsign || "indicatif inconnu")),
        creer("span", { classe: "muted", texte: a.alert_count + " alerte(s) · dernière " + fmt.heure(a.last_alert_at) }));
      bouton.addEventListener("click", () => { filtreAeronef.value = a.icao24; page = 0; chargerAlertes(); zones.alertes.scrollIntoView({ behavior: "smooth" }); });
      return creer("li", {}, bouton);
    }));
    synthese.replaceChildren(
      creer("div", { classe: "tuiles" },
        tuile("Aéronefs suivis", fmt.mesure(s.tracked_aircraft), fmt.mesure(s.observation_count) + " observations"),
        tuile("Alertes", fmt.mesure(s.alerts_total), "sur la source sélectionnée"),
        tuile("Aéronefs concernés", fmt.mesure(s.aircraft_with_alerts), "au moins une alerte")),
      creer("div", { classe: "deux" },
        creer("div", {}, creer("h3", { texte: "Alertes par règle" }), barres),
        creer("div", {}, creer("h3", { texte: "Aéronefs les plus concernés" }),
          s.top_aircraft.length ? concernes : creer("p", { classe: "muted", texte: "Aucun aéronef en alerte." }))));
  }

  // --- Liste filtrée ---------------------------------------------------------
  const filtreAeronef = creer("input", { id: "filtre-icao", maxlength: "6", placeholder: "tous", pattern: "[0-9a-fA-F]{6}", title: "6 caractères hexadécimaux" });
  const filtreRegle = creer("select", { id: "filtre-regle" }, creer("option", { value: "", texte: "Toutes" }),
    ...Object.entries(NOMS).map(([code, nom]) => creer("option", { value: code, texte: code + " · " + nom })));
  const filtreDebut = creer("input", { id: "filtre-debut", type: "datetime-local", step: "1" });
  const filtreFin = creer("input", { id: "filtre-fin", type: "datetime-local", step: "1" });
  const filtres = creer("form", { classe: "ligne" },
    creer("div", {}, creer("label", { for: "filtre-icao", texte: "Aéronef (ICAO24)" }), filtreAeronef),
    creer("div", {}, creer("label", { for: "filtre-regle", texte: "Règle" }), filtreRegle),
    creer("div", {}, creer("label", { for: "filtre-debut", texte: "Début (UTC)" }), filtreDebut),
    creer("div", {}, creer("label", { for: "filtre-fin", texte: "Fin (UTC)" }), filtreFin),
    creer("button", { classe: "btn", type: "submit", texte: "Filtrer" }),
    creer("button", { classe: "btn btn-secondaire", type: "reset", texte: "Effacer" }));
  const messageAlertes = creer("p", { classe: "muted", "aria-live": "polite" });
  const corps = creer("tbody");
  const tableau = creer("div", { classe: "tableau-zone", hidden: "" }, creer("table", {},
    creer("thead", {}, creer("tr", {}, ...["Déclenchée le", "Aéronef", "Règle", "Valeur", "Seuil", "Explication"]
      .map(titre => creer("th", { scope: "col", texte: titre })))), corps));
  const precedent = creer("button", { classe: "btn btn-secondaire", type: "button", texte: "Précédentes" });
  const suivant = creer("button", { classe: "btn btn-secondaire", type: "button", texte: "Suivantes" });
  const position = creer("span", { classe: "muted" });
  const pagination = creer("div", { classe: "pagination", hidden: "" }, precedent, suivant, position);
  zones.alertes.replaceChildren(creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Alertes" })),
    filtres, messageAlertes, tableau, pagination);

  let page = 0, demande = 0;
  async function chargerAlertes() {
    const numero = ++demande;
    messageAlertes.textContent = "Chargement des alertes…";
    let reponse;
    try {
      reponse = await api.get("/alerts", { icao24: filtreAeronef.value.trim().toLowerCase(), rule: filtreRegle.value,
        start: champVersIso(filtreDebut.value), end: champVersIso(filtreFin.value), limit: PAGE, offset: page * PAGE });
    } catch (erreur) {
      if (numero === demande) { tableau.hidden = true; pagination.hidden = true; messageAlertes.textContent = "Alertes indisponibles : " + erreur.message; }
      return;
    }
    if (numero !== demande) return;
    corps.replaceChildren(...reponse.alerts.map(a => {
      const ouvrir = creer("button", { type: "button", classe: "lien", texte: fmt.date(a.triggered_at), title: "Ouvrir le détail" });
      ouvrir.addEventListener("click", evenement => { evenement.stopPropagation(); ctx.ouvrirAlerte(a.id); });
      const ligne = creer("tr", { classe: "cliquable" },
        creer("td", {}, ouvrir),
        creer("td", {}, creer("span", { classe: "code", texte: a.icao24 }), a.callsign ? " · " + a.callsign : ""),
        creer("td", {}, creer("span", { classe: "badge badge-alerte", texte: a.rule_code })),
        creer("td", { texte: fmt.mesure(a.observed_value, a.unit, 1) }),
        creer("td", { texte: fmt.mesure(a.threshold, a.unit, 1) + " (v" + a.rule_version + ")" }),
        creer("td", { classe: "libre", texte: a.message }));
      ligne.addEventListener("click", () => ctx.ouvrirAlerte(a.id));
      return ligne;
    }));
    tableau.hidden = !reponse.total;
    pagination.hidden = reponse.total <= PAGE;
    precedent.disabled = page === 0;
    suivant.disabled = (page + 1) * PAGE >= reponse.total;
    position.textContent = "Alertes " + (page * PAGE + 1) + " à " + Math.min((page + 1) * PAGE, reponse.total) + " sur " + reponse.total;
    messageAlertes.textContent = reponse.message || reponse.total + " alerte(s), de la plus récente à la plus ancienne. Clique sur une ligne pour le détail.";
  }

  filtres.addEventListener("submit", evenement => {
    evenement.preventDefault();
    if (filtreDebut.value && filtreFin.value && filtreDebut.value >= filtreFin.value) { messageAlertes.textContent = "Le début doit précéder la fin."; return; }
    page = 0; chargerAlertes();
  });
  filtres.addEventListener("reset", () => setTimeout(() => { page = 0; chargerAlertes(); }));
  precedent.addEventListener("click", () => { page -= 1; chargerAlertes(); });
  suivant.addEventListener("click", () => { page += 1; chargerAlertes(); });

  let visible = false;
  function recharger() { if (visible) { chargerSynthese(); chargerAlertes(); } }
  etat.on(["source"], () => { page = 0; zones.detail.hidden = true; recharger(); });
  return {
    afficher() { visible = true; recharger(); },
    masquer() { visible = false; },
  };
}
