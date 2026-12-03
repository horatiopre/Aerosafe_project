// Lot 4 — Carte et trajectoires (Alexandre Louis).
//
// Ce module affiche la vue d'ensemble (dernière position de chaque aéronef), la
// trajectoire de l'aéronef sélectionné et le rejeu temporel de cette trajectoire.
// Il ne connaît que trois choses fournies par l'application (Lot 5) :
//   ctx.api   pour interroger l'API,
//   ctx.etat  pour lire et modifier la sélection commune (aéronef, période, source),
//   ctx.fmt   pour afficher dates et mesures comme les autres modules.
import { ReplayClock } from "./rejeu.js";

const COULEURS = { position: "#087b83", derniere: "#e99b22", rejeu: "#854bc2" };
const INTERRUPTION_MS = 300000; // au-delà de 5 minutes sans mesure, on ne relie pas les points
const CENTRE_PARIS = [49, 2.25];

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

export function init(conteneur, ctx) {
  const { api, etat, fmt } = ctx;
  const L = window.L;

  // --- Structure de la zone carte -------------------------------------------
  const compteur = creer("span", { classe: "muted", texte: "" });
  const boutonEnsemble = creer("button", { type: "button", classe: "btn btn-secondaire", texte: "Vue d’ensemble" });
  const boutonRecentrer = creer("button", { type: "button", classe: "btn btn-secondaire", texte: "Recentrer" });
  const caseFond = creer("input", { type: "checkbox", id: "carte-fond", checked: "" });
  const avertissement = creer("div", { classe: "note note-attention", role: "status", hidden: "" });
  const zoneCarte = creer("div", { classe: "carte-zone", "aria-label": "Carte des positions aériennes" });
  const message = creer("p", { classe: "muted", "aria-live": "polite" });

  const boutonLire = creer("button", { type: "button", classe: "btn", texte: "Lire", disabled: "", "aria-pressed": "false" });
  const boutonDebut = creer("button", { type: "button", classe: "btn btn-secondaire", texte: "Au début", disabled: "" });
  const curseur = creer("input", { type: "range", id: "rejeu-curseur", min: "0", max: "1", value: "0", step: "1", disabled: "" });
  const vitesse = creer("select", { id: "rejeu-vitesse", disabled: "" });
  for (const facteur of [1, 10, 30, 60]) {
    const option = creer("option", { value: String(facteur), texte: facteur + "×" });
    if (facteur === 30) option.selected = true;
    vitesse.append(option);
  }
  const instantRejeu = creer("p", { classe: "muted", texte: "—" });
  const mesureRejeu = creer("p", { classe: "muted rejeu-mesure" });
  const aideRejeu = creer("p", { classe: "muted", texte: "Choisis un aéronef avec au moins deux positions." });

  conteneur.replaceChildren(
    creer("div", { classe: "panneau-entete" },
      creer("h2", { texte: "Carte" }), compteur,
      creer("div", { classe: "panneau-actions" }, boutonEnsemble, boutonRecentrer,
        creer("label", { classe: "case", for: "carte-fond" }, caseFond, "Fond OpenStreetMap"))),
    avertissement, zoneCarte, message,
    creer("div", { classe: "legende" },
      creer("span", {}, creer("i", { classe: "pastille", style: "background:" + COULEURS.position }), "Position"),
      creer("span", {}, creer("i", { classe: "pastille", style: "background:" + COULEURS.derniere }), "Dernière connue"),
      creer("span", {}, creer("i", { classe: "pastille", style: "background:" + COULEURS.rejeu }), "Rejeu")),
    creer("section", { classe: "rejeu", "aria-labelledby": "rejeu-titre" },
      creer("h3", { id: "rejeu-titre", texte: "Rejouer la trajectoire" }), aideRejeu,
      creer("div", { classe: "rejeu-commandes" }, boutonLire, boutonDebut,
        creer("label", { for: "rejeu-vitesse", texte: "Vitesse" }), vitesse),
      creer("label", { for: "rejeu-curseur", classe: "sr-only", texte: "Instant du rejeu" }), curseur,
      instantRejeu, mesureRejeu,
      creer("p", { classe: "muted", texte: "Le repère violet montre la dernière mesure atteinte. Aucune position intermédiaire n’est calculée." })),
  );

  function avertir(texte) { avertissement.hidden = false; avertissement.textContent = texte; }

  // --- Carte Leaflet ---------------------------------------------------------
  let carte = null, calque = null, tuiles = null;
  if (L) {
    carte = L.map(zoneCarte, { preferCanvas: true }).setView(CENTRE_PARIS, 8);
    tuiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    });
    // Sans Internet, le fond échoue mais les positions restent tracées sur fond neutre.
    tuiles.on("tileerror", () => avertir("Fond de carte indisponible (pas de connexion ?). Les positions restent affichées."));
    tuiles.addTo(carte);
    calque = L.featureGroup().addTo(carte);
  } else {
    avertir("La bibliothèque cartographique n’a pas pu être chargée. La recherche, les courbes et le tableau restent disponibles.");
    boutonRecentrer.disabled = true;
    caseFond.disabled = true;
  }

  function infobulle(aeronef, point) {
    const boite = creer("div", { classe: "infobulle" },
      creer("strong", { texte: (aeronef.callsign || "Sans indicatif") + " · " + aeronef.icao24 }));
    for (const ligne of [
      fmt.date(point.position_time),
      "Altitude : " + fmt.mesure(point.baro_altitude_m, "m"),
      "Vitesse : " + fmt.mesure(point.velocity_mps, "m/s", 1),
      "Route : " + fmt.mesure(point.true_track_deg, "°", 1),
    ]) boite.append(creer("div", { texte: ligne }));
    return boite;
  }

  function recentrer() {
    if (carte && calque.getLayers().length) carte.fitBounds(calque.getBounds(), { padding: [35, 35], maxZoom: 11 });
  }

  // --- Rejeu -----------------------------------------------------------------
  let horloge = null, points = [], aeronefTrace = null, repere = null;
  let lecture = false, animation = null, derniereImage = null;

  function pause() {
    lecture = false;
    if (animation !== null) cancelAnimationFrame(animation);
    animation = null; derniereImage = null;
    boutonLire.textContent = "Lire";
    boutonLire.setAttribute("aria-pressed", "false");
  }

  function preparerRejeu() {
    pause();
    if (repere) { repere.remove(); repere = null; }
    horloge = points.length ? new ReplayClock(points) : null;
    const actif = Boolean(carte && horloge && horloge.duration > 0);
    for (const commande of [boutonLire, boutonDebut, curseur, vitesse]) commande.disabled = !actif;
    curseur.max = horloge?.duration || 1;
    curseur.value = 0;
    aideRejeu.textContent = !carte ? "Rejeu indisponible : carte non chargée."
      : actif ? "Lecture historique, de la première à la dernière observation."
      : "Choisis un aéronef avec au moins deux positions.";
    instantRejeu.textContent = "—";
    mesureRejeu.textContent = "";
    if (actif) afficherRejeu();
  }

  function afficherRejeu() {
    const image = horloge.frame(), point = points[image.index];
    curseur.value = horloge.offset;
    curseur.setAttribute("aria-valuetext", fmt.date(new Date(image.time).toISOString()));
    instantRejeu.textContent = fmt.date(new Date(image.time).toISOString()) + (image.ended ? " · Fin" : "");
    mesureRejeu.textContent = image.gap
      ? "Interruption : aucune nouvelle position depuis plus de 5 minutes."
      : "Mesure de " + fmt.heure(point.position_time) + " · Altitude : " + fmt.mesure(point.baro_altitude_m, "m")
        + " · Vitesse : " + fmt.mesure(point.velocity_mps, "m/s", 1);
    if (image.gap) { if (repere) { repere.remove(); repere = null; } return; }
    const position = [point.latitude_deg, point.longitude_deg];
    if (!repere) {
      repere = L.circleMarker(position, { radius: 10, color: "#fff", weight: 3, fillColor: COULEURS.rejeu, fillOpacity: 1 }).addTo(carte);
    }
    repere.setLatLng(position);
    repere.bringToFront();
  }

  function avancer(maintenant) {
    if (!lecture) return;
    if (derniereImage !== null) horloge.advance(maintenant - derniereImage, Number(vitesse.value));
    derniereImage = maintenant;
    afficherRejeu();
    if (horloge.frame().ended) { pause(); return; }
    animation = requestAnimationFrame(avancer);
  }

  boutonLire.addEventListener("click", () => {
    if (lecture) { pause(); return; }
    if (!horloge || !horloge.duration) return;
    if (horloge.frame().ended) horloge.seek(0);
    lecture = true;
    boutonLire.textContent = "Pause";
    boutonLire.setAttribute("aria-pressed", "true");
    afficherRejeu();
    animation = requestAnimationFrame(avancer);
  });
  boutonDebut.addEventListener("click", () => { pause(); horloge.seek(0); afficherRejeu(); });
  curseur.addEventListener("input", () => { pause(); horloge.seek(Number(curseur.value)); afficherRejeu(); });
  vitesse.addEventListener("change", () => { derniereImage = null; });
  document.addEventListener("visibilitychange", () => { if (document.hidden) pause(); });

  // --- Tracés ----------------------------------------------------------------
  let demande = 0; // ignore la réponse d'une demande dépassée par une plus récente

  async function tracerEnsemble() {
    const numero = ++demande;
    points = []; aeronefTrace = null; preparerRejeu();
    message.textContent = "Chargement des positions…";
    let reponse;
    try {
      reponse = await api.get("/aircraft");
    } catch (erreur) {
      if (numero === demande) message.textContent = "Positions indisponibles : " + erreur.message;
      return;
    }
    if (numero !== demande) return;
    if (calque) calque.clearLayers();
    compteur.textContent = reponse.aircraft.length + " aéronef(s) avec position";
    message.textContent = reponse.aircraft.length
      ? "Clique sur un aéronef pour afficher sa trajectoire."
      : (reponse.message || "Aucune position enregistrée pour cette source.");
    if (!calque) return;
    for (const aeronef of reponse.aircraft) {
      L.circleMarker([aeronef.latitude_deg, aeronef.longitude_deg], {
        radius: 6, color: "#fff", weight: 1, fillColor: COULEURS.position, fillOpacity: 0.9,
      }).bindTooltip((aeronef.callsign || aeronef.icao24))
        .on("click", () => etat.set({ icao24: aeronef.icao24 }))
        .addTo(calque);
    }
    recentrer();
  }

  async function tracerTrajectoire() {
    const { icao24, debut, fin } = etat.get();
    const numero = ++demande;
    message.textContent = "Chargement de la trajectoire…";
    let reponse;
    try {
      reponse = await api.get("/aircraft/" + icao24 + "/trajectory", { start: debut, end: fin });
    } catch (erreur) {
      if (numero === demande) message.textContent = "Trajectoire indisponible : " + erreur.message;
      return;
    }
    if (numero !== demande) return;
    if (calque) calque.clearLayers();
    points = reponse.points;
    aeronefTrace = { icao24, callsign: points.at(-1)?.callsign };
    compteur.textContent = points.length + " position(s)";
    if (!points.length) {
      message.textContent = reponse.message || "Aucune position sur cette période.";
    } else if (points.length === 1) {
      message.textContent = "Un seul point enregistré : il faut plusieurs collectes pour tracer un déplacement.";
    } else {
      message.textContent = "Trajectoire de " + fmt.heure(points[0].position_time) + " à " + fmt.heure(points.at(-1).position_time)
        + (reponse.excluded_observations ? " · " + reponse.excluded_observations + " observation(s) sans position écartée(s)" : "");
    }
    if (calque && points.length) {
      const dernier = points.at(-1);
      let segment = [], precedent = null;
      const terminer = () => {
        if (segment.length > 1) L.polyline(segment, { color: COULEURS.position, weight: 3, opacity: 0.8 }).addTo(calque);
        segment = [];
      };
      for (const point of points) {
        // La carte n'invente pas de parcours entre deux mesures trop éloignées dans le temps.
        if (precedent && (Date.parse(point.position_time) - Date.parse(precedent.position_time) > INTERRUPTION_MS
            || Math.abs(point.longitude_deg - precedent.longitude_deg) > 180)) terminer();
        segment.push([point.latitude_deg, point.longitude_deg]);
        precedent = point;
        L.circleMarker([point.latitude_deg, point.longitude_deg], {
          radius: point === dernier ? 8 : 4, color: "#fff", weight: 2,
          fillColor: point === dernier ? COULEURS.derniere : COULEURS.position, fillOpacity: 1,
        }).bindPopup(() => infobulle(aeronefTrace, point)).addTo(calque);
      }
      terminer();
      recentrer();
    }
    preparerRejeu();
  }

  function actualiser() {
    boutonEnsemble.disabled = !etat.get().icao24;
    if (etat.get().icao24) tracerTrajectoire(); else tracerEnsemble();
  }

  boutonEnsemble.addEventListener("click", () => etat.set({ icao24: null, debut: null, fin: null }));
  boutonRecentrer.addEventListener("click", recentrer);
  caseFond.addEventListener("change", () => {
    if (!carte) return;
    if (caseFond.checked) tuiles.addTo(carte); else carte.removeLayer(tuiles);
  });

  etat.on(["icao24", "debut", "fin", "source"], actualiser);
  actualiser();

  // La carte doit recalculer sa taille quand sa zone devient visible.
  return { afficher() { if (carte) { carte.invalidateSize(); } } };
}
