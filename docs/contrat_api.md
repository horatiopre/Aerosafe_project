# Contrat d'API AeroSafe, version 1.0

Ce document est l'accord entre l'API (lot 2) et l'interface (lots 4, 5 et 6). La référence
exécutable est la documentation générée par FastAPI : <http://localhost:8000/api/docs>.

## Règles générales

- Toutes les routes commencent par `/api`. L'interface est servie à la racine `/`.
- Format JSON. Les dates sont en UTC, au format ISO 8601 avec `Z` : `2026-11-20T10:14:10Z`.
- Une valeur absente vaut `null`. Elle n'est jamais remplacée par `0`.
- Les noms de champs sont ceux de la base : anglais, unité en suffixe (`baro_altitude_m`, `velocity_mps`, `true_track_deg`).
- Paramètre `source` sur presque toutes les routes : `opensky` (défaut) ou `synthetic` (jeu de démonstration). Les deux ne sont jamais mélangées.
- Période : `start` inclus, `end` exclu, tous deux facultatifs.
- Authentification : en-tête `Authorization: Bearer <jeton>`.

## Codes de réponse

| Code | Signification |
|---|---|
| 200 | Réussite. Une liste vide est une réussite, avec un champ `message` qui l'explique |
| 401 | Pas de jeton, jeton invalide ou expiré, ou identifiants faux |
| 403 | Connecté, mais le profil n'a pas le droit |
| 404 | Aéronef ou alerte introuvable |
| 422 | Paramètre invalide (identifiant, période, seuil) |
| 503 | Base de données indisponible |

Le corps d'une erreur est toujours `{"detail": "explication lisible"}`.

## Routes

| Méthode et route | Fonction | Profil | Réponse principale |
|---|---|---|---|
| `POST /api/auth/login` | F01 | public | `access_token`, `token_type`, `role`, `username` |
| `GET /api/auth/me` | F01 | connecté | `username`, `role` |
| `GET /api/health` | | public | `{"status": "ok"}` |
| `GET /api/status` | | connecté | `mode` (`direct`, `local`, `demonstration`, `vide`), `message`, `observation_count`, `aircraft_count`, `last_contact`, `data_age_s`, `observations_by_source` |
| `GET /api/aircraft` | F04 | connecté | `aircraft[]` : dernière position valide de chaque aéronef |
| `GET /api/aircraft/search?q=` | F02 | connecté | `results[]` : `icao24`, `callsign`, `observation_count`, `first_seen`, `last_seen` |
| `GET /api/aircraft/{icao24}` | F02 | connecté | la fiche, mêmes champs |
| `GET /api/aircraft/{icao24}/observations` | F03 | connecté | `observations[]`, triées par dernier contact |
| `GET /api/aircraft/{icao24}/trajectory` | F04 | connecté | `points[]` (positions valides triées), `excluded_observations` |
| `GET /api/aircraft/{icao24}/stats` | F05 | connecté | `observation_count`, `altitude` et `velocity` (`unit`, `min`, `max`, `mean`, `missing`), `series[]`, `alerts[]` (vide pour un Utilisateur) |
| `GET /api/alerts` | F07 | superviseur | `total`, `alerts[]`. Filtres `icao24`, `rule`, `start`, `end`, pagination `limit`, `offset` |
| `GET /api/alerts/{id}` | F07 | superviseur | l'alerte, `current_threshold`, `source_observations[]` |
| `GET /api/dashboard` | F07 | superviseur | `tracked_aircraft`, `alerts_total`, `alerts_by_rule`, `aircraft_with_alerts`, `top_aircraft[]`, `recent_alerts[]` |
| `GET /api/rules` | F08 | superviseur | les cinq règles : `code`, `name`, `description`, `threshold`, `unit`, `parameters`, `version`, `updated_at` |
| `PATCH /api/rules/{code}` | F08 | superviseur | corps `{"threshold": 4.5}`, renvoie la règle avec sa nouvelle version |
| `POST /api/rules/evaluate` | F06 | superviseur | `alertes_creees`, `alertes_deja_presentes`, `par_regle` |

## Exemple

```
POST /api/auth/login        (formulaire : username=superviseur, password=superviseur123)
200 {"access_token": "eyJ...", "token_type": "bearer", "role": "superviseur", "username": "superviseur"}

GET /api/alerts?source=synthetic&rule=R3&limit=1
Authorization: Bearer eyJ...
200 {"source": "synthetic", "start": null, "end": null, "total": 2, "message": null,
     "alerts": [{"id": 6, "icao24": "e0000c", "callsign": "MULTI", "source": "synthetic",
                 "rule_code": "R3", "rule_version": 1, "triggered_at": "2026-11-20T10:14:10Z",
                 "observed_value": 50.0, "threshold": 25.0, "unit": "m/s",
                 "message": "Altitude : -500 m en 10 s, soit 50.0 m/s (seuil 25 m/s)."}]}
```

## Changer ce contrat

Toute modification d'une route passe par une pull request qui modifie en même temps ce fichier,
le code et les tests de `api/tests/`. Le test `test_toutes_les_routes_de_l_api_sont_dans_la_matrice`
échoue si une route est ajoutée sans test d'accès.
