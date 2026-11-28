# Lot 3 et lot 6 : règles, alertes, graphiques (Adam Verley)

## Ce que fait le lot 3

Il applique cinq règles aux observations enregistrées et crée une alerte quand une valeur
dépasse strictement son seuil. Chaque alerte garde la valeur observée, le seuil et la version
de la règle au moment du déclenchement, ainsi que les observations qui l'ont provoquée.

| Fichier | Rôle |
|---|---|
| `regles/calculs.py` | Les cinq calculs, en fonctions pures : des observations en entrée, des déclenchements en sortie, aucune base |
| `regles/depot.py` | Tout le SQL des règles et des alertes |
| `regles/moteur.py` | Lit les observations, appelle les calculs, enregistre les alertes |
| `regles/__main__.py` | Ligne de commande : `evaluer`, `regles`, `alertes` |
| `migrations/002_regles_alertes.sql` | Tables `regle`, `regle_version`, `alerte`, `alerte_observation` |
| `scripts/generer_jeu_etalon.py` | Fabrique le jeu de démonstration |
| `data/jeu_etalon.jsonl`, `data/alertes_attendues.json` | Le jeu et les 9 alertes qu'il doit produire |

## Les cinq règles

Les seuils sont des valeurs par défaut, modifiables par le Superviseur. **Ils sont à faire
valider par l'enseignante** : le sujet ne les fixe pas.

| Règle | Ce qu'elle mesure | Seuil | Précisions |
|---|---|---|---|
| R1 Contact perdu | Temps écoulé depuis le dernier contact de l'aéronef | 300 s | L'horloge de référence est le contact le plus récent de la source, pas l'heure du poste : un jeu enregistré donne le même résultat aujourd'hui et dans un an. Au-delà de 3 600 s, l'aéronef est considéré sorti de la zone |
| R2 Position ancienne | Dernier contact moins dernière position valide | 60 s | L'aéronef parle encore mais sa position n'est plus rafraîchie. Indépendante de R1 |
| R3 Variation d'altitude | Écart d'altitude divisé par le temps, entre deux observations consécutives | 25 m/s | Ignorée si les deux mesures sont séparées de plus de 60 s |
| R4 Variation de vitesse | Écart de vitesse divisé par le temps | 5 m/s² | Même fenêtre de 60 s |
| R5 Changement de direction | Écart de route sur le cercle | 90° | De 350° à 10° l'écart vaut 20°, pas 340°. Fenêtre de 30 s, ignorée sous 30 m/s |

Une règle ne se déclenche jamais sur une valeur absente : pas de mesure, pas de calcul.
Une valeur exactement égale au seuil ne déclenche pas (comparaison stricte), et le jeu étalon
contient ce cas limite pour chaque règle.

## Pourquoi ces choix

- **Calculs séparés de la base** : `calculs.py` se teste en quelques millisecondes, sans PostgreSQL, avec des listes d'observations écrites à la main.
- **Pas de doublon d'alerte** : chaque alerte porte une clé `règle:source:aéronef:observations` unique. Relancer l'analyse sur les mêmes données ne crée rien.
- **Seuils versionnés** : modifier un seuil ajoute une ligne dans `regle_version`. Une alerte ancienne affiche toujours le seuil qui l'a déclenchée.
- **Un jeu étalon généré par script** : le résultat attendu est connu d'avance (9 alertes), donc le test du moteur compare la sortie réelle à la sortie attendue, ligne par ligne.

## Ce que fait le lot 6

`web/js/graphiques.js` trace avec Chart.js l'altitude et la vitesse dans le temps, avec un
repère vertical à l'instant de chaque alerte. Les deux mesures ont deux graphiques séparés,
parce que leurs échelles n'ont rien à voir. Une valeur absente coupe la courbe au lieu de la
faire tomber à zéro. `web/js/detail_alerte.js` affiche une alerte : valeur, seuil, version,
observations d'origine.

## Tests

`regles/tests/test_calculs.py` et `regles/tests/test_moteur.py` (38 tests).
