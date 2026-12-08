// Lot 5 — Outils d'affichage partagés par tous les modules de l'interface.

// Crée un élément. Le texte passe toujours par textContent : une donnée venue de
// l'API ne peut jamais être interprétée comme du HTML (protection contre l'injection).
export function creer(balise, attributs = {}, ...enfants) {
  const element = document.createElement(balise);
  for (const [nom, valeur] of Object.entries(attributs)) {
    if (nom === "texte") element.textContent = valeur;
    else if (nom === "classe") element.className = valeur;
    else element.setAttribute(nom, valeur);
  }
  element.append(...enfants.filter(enfant => enfant !== null && enfant !== undefined));
  return element;
}

const deuxChiffres = nombre => String(nombre).padStart(2, "0");
const ABSENT = "Non disponible";

export const fmt = {
  absent: ABSENT,
  // 2026-11-20T10:14:05Z -> "20/11/2026 10:14:05 UTC". Tout est affiché en UTC, comme dans la base.
  date(iso) {
    if (!iso) return ABSENT;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return ABSENT;
    return deuxChiffres(d.getUTCDate()) + "/" + deuxChiffres(d.getUTCMonth() + 1) + "/" + d.getUTCFullYear() + " " + fmt.heure(iso) + " UTC";
  },
  heure(iso) {
    if (!iso) return ABSENT;
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return ABSENT;
    return deuxChiffres(d.getUTCHours()) + ":" + deuxChiffres(d.getUTCMinutes()) + ":" + deuxChiffres(d.getUTCSeconds());
  },
  // Une valeur absente n'est jamais affichée comme 0.
  mesure(valeur, unite = "", decimales = 0) {
    if (valeur === null || valeur === undefined || Number.isNaN(valeur)) return ABSENT;
    const nombre = Number(valeur).toLocaleString("fr-FR", { minimumFractionDigits: 0, maximumFractionDigits: decimales });
    return unite ? nombre + (unite === "°" ? "" : " ") + unite : nombre;
  },
  duree(secondes) {
    if (secondes === null || secondes === undefined) return ABSENT;
    if (secondes < 120) return secondes + " s";
    if (secondes < 7200) return Math.round(secondes / 60) + " min";
    if (secondes < 172800) return Math.round(secondes / 3600) + " h";
    return Math.round(secondes / 86400) + " j";
  },
};

// Champ <input type="datetime-local"> saisi en UTC <-> instant ISO 8601 attendu par l'API.
export function champVersIso(valeur) {
  return valeur ? (valeur.length === 16 ? valeur + ":00Z" : valeur + "Z") : null;
}
export function isoVersChamp(iso) {
  return iso ? iso.slice(0, 19) : "";
}
