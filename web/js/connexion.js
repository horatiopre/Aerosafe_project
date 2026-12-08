// Lot 5 — F01 : écran de connexion.
import { api, session } from "./api.js";

export function init(surConnexion) {
  const formulaire = document.getElementById("formulaire-connexion");
  const erreur = document.getElementById("erreur-connexion");
  formulaire.addEventListener("submit", async evenement => {
    evenement.preventDefault();
    erreur.hidden = true;
    const bouton = formulaire.querySelector("button");
    bouton.disabled = true;
    try {
      const reponse = await api.connexion(formulaire.username.value, formulaire.password.value);
      session.ecrire(reponse);
      formulaire.reset();
      surConnexion(reponse);
    } catch (probleme) {
      erreur.textContent = probleme.message;
      erreur.hidden = false;
      formulaire.password.value = "";
      formulaire.password.focus();
    } finally {
      bouton.disabled = false;
    }
  });
}
