// Lot 5 — F08 : consultation des règles et modification des seuils (Superviseur).
import { creer } from "./outils.js";

export function init(zone, ctx) {
  const { api, fmt } = ctx;
  const liste = creer("div");
  const bilan = creer("p", { classe: "note", role: "status", hidden: "" });
  const relancer = creer("button", { classe: "btn", type: "button", texte: "Relancer l'analyse" });
  zone.replaceChildren(
    creer("div", { classe: "panneau-entete" }, creer("h2", { texte: "Règles de détection" }),
      creer("div", { classe: "panneau-actions" }, relancer)),
    creer("p", { classe: "muted", texte: "Une alerte est créée quand la valeur observée dépasse strictement le seuil. "
      + "Modifier un seuil crée une nouvelle version de la règle : les alertes déjà enregistrées gardent le seuil qui les a déclenchées. "
      + "« Relancer l'analyse » applique les seuils actuels aux observations de la source sélectionnée." }),
    bilan, liste);

  function carte(regle) {
    const champ = creer("input", { type: "number", step: "any", min: "0", required: "", value: String(regle.threshold),
      id: "seuil-" + regle.code, "aria-label": "Seuil de " + regle.code + " en " + regle.unit });
    const retour = creer("span", { classe: "muted", "aria-live": "polite" });
    const formulaire = creer("form", {}, creer("label", { for: "seuil-" + regle.code, classe: "sr-only", texte: "Seuil" }), champ,
      creer("span", { texte: regle.unit }), creer("button", { classe: "btn btn-secondaire", type: "submit", texte: "Enregistrer" }));
    formulaire.addEventListener("submit", async evenement => {
      evenement.preventDefault();
      const valeur = Number(champ.value);
      if (!(valeur > 0)) { retour.textContent = "Le seuil doit être un nombre positif."; return; }
      if (valeur === regle.threshold) { retour.textContent = "Seuil inchangé."; return; }
      try {
        await api.patch("/rules/" + regle.code, { threshold: valeur });
        await charger();
        bilan.hidden = false;
        bilan.textContent = regle.code + " : seuil passé de " + fmt.mesure(regle.threshold, regle.unit, 2) + " à "
          + fmt.mesure(valeur, regle.unit, 2) + ". Relance l'analyse pour l'appliquer aux observations déjà enregistrées.";
      } catch (erreur) {
        retour.textContent = "Refusé : " + erreur.message;
      }
    });
    return creer("article", { classe: "regle" },
      creer("div", {},
        creer("h3", {}, creer("span", { classe: "badge badge-alerte", texte: regle.code }), regle.name),
        creer("p", { classe: "muted", texte: regle.description }),
        creer("p", { classe: "muted", texte: "Version " + regle.version + " · modifiée le " + fmt.date(regle.updated_at) })),
      creer("div", {}, formulaire, retour));
  }

  async function charger() {
    try {
      const regles = await api.get("/rules");
      liste.replaceChildren(...regles.map(carte));
    } catch (erreur) {
      liste.replaceChildren(creer("p", { classe: "note note-attention", texte: "Règles indisponibles : " + erreur.message }));
    }
  }

  relancer.addEventListener("click", async () => {
    relancer.disabled = true;
    bilan.hidden = false;
    bilan.textContent = "Analyse en cours…";
    try {
      const resultat = await api.post("/rules/evaluate");
      const detail = Object.entries(resultat.par_regle || {}).filter(([, n]) => n).map(([code, n]) => code + " : " + n).join(", ");
      bilan.textContent = resultat.alertes_creees + " nouvelle(s) alerte(s)" + (detail ? " (" + detail + ")" : "")
        + ", " + resultat.alertes_deja_presentes + " déjà enregistrée(s) et non dupliquée(s).";
    } catch (erreur) {
      bilan.textContent = "Analyse impossible : " + erreur.message;
    } finally {
      relancer.disabled = false;
    }
  });

  return { afficher: charger };
}
