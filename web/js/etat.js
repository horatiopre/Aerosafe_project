// Lot 5 — Sélection commune à tous les modules : source, aéronef, période.
// Un module modifie l'état avec set() ; ceux qui se sont abonnés avec on() sont
// prévenus. Les modules ne s'appellent donc jamais directement entre eux.
const valeurs = { source: "opensky", icao24: null, debut: null, fin: null };
const abonnes = [];

export const etat = {
  get() { return { ...valeurs }; },
  set(modifications) {
    const changees = Object.keys(modifications).filter(cle => valeurs[cle] !== modifications[cle]);
    if (!changees.length) return;
    for (const cle of changees) valeurs[cle] = modifications[cle];
    // Chaque abonné est appelé une seule fois, même si plusieurs clés changent.
    for (const { cles, fonction } of [...abonnes]) {
      if (cles.some(cle => changees.includes(cle))) fonction(etat.get());
    }
  },
  on(cles, fonction) { abonnes.push({ cles, fonction }); },
};
