// Lot 6 — Graphiques et lecture des alertes (Adam Verley).
//
// Courbes d'altitude et de vitesse de l'aéronef sélectionné, statistiques de la
// période et repères des alertes. Deux graphiques séparés plutôt qu'un seul à deux
// axes : altitude (m) et vitesse (m/s) n'ont pas la même échelle, et un double axe
// fait croire à des croisements qui n'existent pas.
const COULEUR_ALTITUDE = "#087b83";
const COULEUR_VITESSE = "#3d5a9e";
const COULEUR_ALERTE = "#b3261e";
const GRILLE = "#e3e9ee";
const TEXTE = "#52677a";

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

// Extension Chart.js : trait vertical et étiquette pour chaque alerte, plus un
// réticule vertical qui suit la souris.
const reperes = {
  id: "reperesAeroSafe",
  afterDatasetsDraw(graphique, _args, options) {
    const { ctx, chartArea: zone, scales: { x } } = graphique;
    ctx.save();
    const actif = graphique.tooltip?.getActiveElements?.()[0];
    if (actif) {
      ctx.strokeStyle = "#8696a3"; ctx.lineWidth = 1; ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(actif.element.x, zone.top); ctx.lineTo(actif.element.x, zone.bottom); ctx.stroke();
    }
    for (const alerte of options.alertes || []) {
      const position = x.getPixelForValue(alerte.t);
      if (position < zone.left || position > zone.right) continue;
      ctx.strokeStyle = COULEUR_ALERTE; ctx.lineWidth = 2; ctx.setLineDash([5, 4]);
      ctx.beginPath(); ctx.moveTo(position, zone.top + 16); ctx.lineTo(position, zone.bottom); ctx.stroke();
      // Étiquette : le code de la règle, pour ne pas dépendre de la seule couleur.
      ctx.setLineDash([]);
      ctx.font = "600 11px system-ui, sans-serif";
      const largeur = ctx.measureText(alerte.codes).width + 10;
      const gauche = Math.min(Math.max(position - largeur / 2, zone.left), zone.right - largeur);
      ctx.fillStyle = COULEUR_ALERTE;
      ctx.beginPath(); ctx.roundRect(gauche, zone.top, largeur, 16, 4); ctx.fill();
      ctx.fillStyle = "#fff"; ctx.textBaseline = "middle";
      ctx.fillText(alerte.codes, gauche + 5, zone.top + 8.5);
    }
    ctx.restore();
  },
};

export function init(conteneur, ctx) {
  const { api, etat, fmt } = ctx;
  const Chart = window.Chart;

  const message = creer("p", { classe: "muted", "aria-live": "polite" });
  const tuiles = creer("div", { classe: "tuiles" });
  const toileAltitude = creer("canvas", { role: "img", "aria-label": "Courbe d’altitude dans le temps" });
  const toileVitesse = creer("canvas", { role: "img", "aria-label": "Courbe de vitesse dans le temps" });
  const blocAltitude = creer("figure", { classe: "graphique" },
    creer("figcaption", { texte: "Altitude barométrique (m)" }), creer("div", { classe: "graphique-zone" }, toileAltitude));
  const blocVitesse = creer("figure", { classe: "graphique" },
    creer("figcaption", { texte: "Vitesse au sol (m/s)" }), creer("div", { classe: "graphique-zone" }, toileVitesse));
  const listeAlertes = creer("div", { classe: "alertes-periode" });
  const corps = creer("div", { hidden: "" }, tuiles, blocAltitude, blocVitesse, listeAlertes);
  conteneur.replaceChildren(
    creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Paramètres de vol" })), message, corps);

  if (!Chart) {
    message.textContent = "La bibliothèque de graphiques n’a pas pu être chargée. Les statistiques restent affichées.";
    blocAltitude.hidden = blocVitesse.hidden = true;
  }

  function creerGraphique(toile, couleur, unite, decimales) {
    if (!Chart) return null;
    return new Chart(toile, {
      type: "line",
      data: { datasets: [{ data: [], borderColor: couleur, backgroundColor: couleur, borderWidth: 2,
        pointRadius: 0, pointHoverRadius: 5, pointHitRadius: 12, spanGaps: false, tension: 0 }] },
      options: {
        responsive: true, maintainAspectRatio: false, animation: false, parsing: false,
        interaction: { mode: "index", intersect: false },
        scales: {
          x: { type: "linear", grid: { color: GRILLE }, border: { color: GRILLE },
            ticks: { color: TEXTE, maxTicksLimit: 8, callback: valeur => fmt.heure(new Date(valeur).toISOString()) } },
          y: { grid: { color: GRILLE }, border: { display: false }, ticks: { color: TEXTE, maxTicksLimit: 6 } },
        },
        plugins: {
          legend: { display: false }, // une seule série : le titre du graphique la nomme
          tooltip: { displayColors: false, callbacks: {
            title: elements => fmt.date(new Date(elements[0].parsed.x).toISOString()),
            label: element => fmt.mesure(element.parsed.y, unite, decimales),
          } },
          reperesAeroSafe: { alertes: [] },
        },
      },
      plugins: [reperes],
    });
  }
  const graphiqueAltitude = creerGraphique(toileAltitude, COULEUR_ALTITUDE, "m", 0);
  const graphiqueVitesse = creerGraphique(toileVitesse, COULEUR_VITESSE, "m/s", 1);

  function tuile(titre, valeur, detail) {
    return creer("div", { classe: "tuile" },
      creer("span", { classe: "tuile-titre", texte: titre }),
      creer("strong", { texte: valeur }),
      creer("span", { classe: "muted", texte: detail }));
  }

  function resume(mesure, unite, decimales) {
    if (mesure.mean === null) return ["Non disponible", "aucune mesure sur la période"];
    return [fmt.mesure(mesure.mean, unite, decimales) + " en moyenne",
      "min " + fmt.mesure(mesure.min, unite, decimales) + " · max " + fmt.mesure(mesure.max, unite, decimales)
      + (mesure.missing ? " · " + mesure.missing + " valeur(s) absente(s)" : "")];
  }

  let demande = 0;
  async function actualiser() {
    const { icao24, debut, fin } = etat.get();
    const numero = ++demande;
    if (!icao24) {
      corps.hidden = true;
      message.textContent = "Sélectionne un aéronef pour afficher ses courbes d’altitude et de vitesse.";
      return;
    }
    message.textContent = "Chargement des mesures…";
    let stats;
    try {
      stats = await api.get("/aircraft/" + icao24 + "/stats", { start: debut, end: fin });
    } catch (erreur) {
      if (numero === demande) { corps.hidden = true; message.textContent = "Mesures indisponibles : " + erreur.message; }
      return;
    }
    if (numero !== demande) return;
    if (!stats.observation_count) {
      corps.hidden = true;
      message.textContent = stats.message || "Aucune observation pour cet aéronef sur la période choisie.";
      return;
    }
    corps.hidden = false;
    message.textContent = stats.series.length < 2
      ? "Moins de deux mesures datées : les courbes ne peuvent pas être tracées."
      : "Survole une courbe pour lire une mesure. Une interruption de la courbe signale une valeur absente.";

    const [altitudeValeur, altitudeDetail] = resume(stats.altitude, "m", 0);
    const [vitesseValeur, vitesseDetail] = resume(stats.velocity, "m/s", 1);
    tuiles.replaceChildren(
      tuile("Observations", String(stats.observation_count), stats.series.length + " avec position datée"),
      tuile("Altitude", altitudeValeur, altitudeDetail),
      tuile("Vitesse", vitesseValeur, vitesseDetail));

    // Plusieurs alertes au même instant partagent un seul repère : « R3 R4 ».
    const parInstant = new Map();
    for (const alerte of stats.alerts) {
      const t = Date.parse(alerte.triggered_at);
      parInstant.set(t, [...(parInstant.get(t) || []), alerte.rule_code]);
    }
    const alertes = [...parInstant].map(([t, codes]) => ({ t, codes: codes.join(" ") }));
    const instants = stats.series.map(point => Date.parse(point.time));
    for (const [graphique, champ] of [[graphiqueAltitude, "baro_altitude_m"], [graphiqueVitesse, "velocity_mps"]]) {
      if (!graphique) continue;
      // Une valeur absente devient NaN : Chart.js coupe alors la ligne au lieu de la relier.
      graphique.data.datasets[0].data = stats.series.map((point, i) => ({ x: instants[i], y: point[champ] ?? NaN }));
      graphique.options.plugins.reperesAeroSafe.alertes = alertes;
      graphique.options.scales.x.min = instants[0];
      graphique.options.scales.x.max = instants.at(-1);
      graphique.update();
    }

    listeAlertes.replaceChildren();
    if (stats.alerts.length) {
      listeAlertes.append(creer("h3", { texte: "Alertes sur la période" }));
      for (const alerte of stats.alerts) {
        const bouton = creer("button", { type: "button", classe: "alerte-ligne" },
          creer("span", { classe: "badge badge-alerte", texte: "⚠ " + alerte.rule_code }),
          creer("span", { texte: fmt.heure(alerte.triggered_at) + " — " + alerte.message }));
        bouton.addEventListener("click", () => ctx.ouvrirAlerte(alerte.id));
        listeAlertes.append(bouton);
      }
    }
  }

  etat.on(["icao24", "debut", "fin", "source"], actualiser);
  actualiser();
  return { afficher() { graphiqueAltitude?.resize(); graphiqueVitesse?.resize(); } };
}
