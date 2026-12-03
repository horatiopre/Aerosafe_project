# Lot 1 et lot 4 : données, collecte, carte (Alexandre Louis)

## Ce que fait le lot 1

Il reçoit des observations de vol, vérifie qu'elles sont plausibles, les enregistre dans
PostgreSQL sans doublon et les rend aux autres lots par des fonctions Python. C'est le seul
module qui écrit dans les tables `aeronef` et `observation`.

| Fichier | Rôle |
|---|---|
| `aerosafe/observations.py` | Lit un fichier JSON ou JSONL et valide chaque observation |
| `aerosafe/opensky.py` | Interroge l'API OpenSky et convertit sa réponse dans notre format |
| `aerosafe/storage.py` | Connexion, migrations, import, toutes les requêtes de lecture |
| `aerosafe/__main__.py` | Ligne de commande : `validate`, `import`, `demo`, `collect`, `watch`, `init-db`, `stats`, `trajectory` |
| `migrations/001_initial.sql` | Tables `aeronef` et `observation` |
| `compose.yaml`, `Dockerfile` | Base PostgreSQL et image Python du projet |

## Le format d'une observation

| Champ | Sens | Contrôle |
|---|---|---|
| `icao24` | Identifiant de l'aéronef | 6 caractères hexadécimaux |
| `source` | `synthetic` ou `opensky` | jamais mélangées |
| `callsign` | Indicatif, facultatif | |
| `position_time` | Heure de la position | UTC, peut être absente |
| `last_contact` | Heure du dernier message reçu | UTC, obligatoire |
| `latitude_deg`, `longitude_deg` | Position | -90 à 90, -180 à 180, toutes deux présentes ou toutes deux absentes |
| `baro_altitude_m` | Altitude barométrique en mètres | |
| `velocity_mps` | Vitesse sol en mètres par seconde | positive |
| `true_track_deg` | Route en degrés | 0 inclus à 360 exclu |

Une mesure absente reste `null` jusqu'à l'écran. La remplacer par 0 créerait de fausses
alertes : un avion à 0 m d'altitude entre deux mesures à 9 000 m.

## Pourquoi ces choix

- **Une empreinte par observation** (`fingerprint`, SHA-256 du contenu) avec une contrainte d'unicité : importer deux fois le même fichier n'ajoute rien. C'est l'exigence « pas de doublon ».
- **Tout l'import dans une transaction** : si une ligne du fichier est invalide, rien n'est écrit.
- **Des migrations numérotées, avec somme de contrôle** : la base de chaque membre a exactement le même schéma, et un fichier SQL modifié après coup est détecté.
- **Requêtes paramétrées partout** (`%s`) : pas d'injection SQL possible par un identifiant ou une recherche.
- **Cache de la dernière collecte** dans `captures/` : si OpenSky ne répond pas, la collecte continue avec la dernière réponse connue, marquée `cache` et non `live`.

## Ce que fait le lot 4

`web/js/carte.js` affiche avec Leaflet la dernière position de chaque aéronef, puis la
trajectoire de celui qu'on sélectionne. `web/js/rejeu.js` contient l'horloge du rejeu, sans
aucun accès à la page, ce qui permet de la tester avec `node --test`.

- La trajectoire n'est pas tracée entre deux positions séparées de plus de cinq minutes : la carte ne dessine pas un parcours qu'on n'a pas observé.
- Le rejeu ne calcule aucune position intermédiaire : le repère saute de mesure en mesure.
- Leaflet est copié dans `web/vendor/` : l'application fonctionne sans Internet, seul le fond OpenStreetMap disparaît.

## Tests

`tests/test_observations.py`, `tests/test_opensky.py`, `tests/test_postgres.py` (41 tests) et
`tests/rejeu.test.mjs` (6 tests).
