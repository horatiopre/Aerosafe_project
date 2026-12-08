# AeroSafe

Application web de surveillance et d'analyse de données aéronautiques. Elle enregistre des
observations de vol (positions, altitude, vitesse, route), les affiche sur une carte et en
courbes, détecte cinq situations anormales (règles R1 à R5) et les présente à un superviseur.

Projet fil rouge IPSA, Bachelor 3, Génie Logiciel et Développement Opérationnel.
Équipe : Alexandre Louis, Adam Verley, Horatio Presse.

Le dossier complet du projet (choix techniques, architecture, règles, tests) est dans
[docs/dossier_projet.md](docs/dossier_projet.md).

## Lancer l'application

Il faut seulement [Docker Desktop](https://www.docker.com/products/docker-desktop/), démarré.
Les commandes sont à taper dans PowerShell, depuis le dossier du projet.

```powershell
# 1. Créer le fichier de configuration local (une seule fois)
Copy-Item .env.example .env
docker run --rm python:3.12-slim python -c "import secrets; print(secrets.token_hex(32))"
# Coller la valeur affichée après SECRET_KEY= dans le fichier .env

# 2. Lancer la base et l'application
docker compose up -d --build --wait

# 3. Charger le jeu de démonstration (12 aéronefs fictifs, 9 alertes)
docker compose run --rm demo
```

Ouvrir ensuite <http://localhost:8000>.

| Compte de démonstration | Mot de passe | Ce qu'il voit |
|---|---|---|
| `utilisateur` | `utilisateur123` | Recherche, carte, rejeu, courbes, observations |
| `superviseur` | `superviseur123` | La même chose, plus les alertes, la synthèse et les seuils |

Ces comptes sont créés au premier démarrage quand `COMPTES_DEMO=true` dans `.env`. Ils servent
à la démonstration locale uniquement.

Pour arrêter : `docker compose down`. Pour tout effacer, données comprises : `docker compose down -v`.

## Utiliser de vraies données OpenSky

```powershell
# Une collecte ponctuelle sur la région parisienne
docker compose run --rm outils aerosafe collect
# Collecte toutes les 30 secondes, avec calcul des alertes après chaque passage
docker compose --profile collecte up -d
```

Sans compte, OpenSky limite à 400 crédits par jour. Avec un « client API » créé sur le compte
OpenSky (gratuit), la limite passe à 4 000 : renseigner `OPENSKY_CLIENT_ID` et
`OPENSKY_CLIENT_SECRET` dans `.env`. Dans l'interface, choisir « Données OpenSky » en haut à droite.

## Ça ne se lance pas ?

| Ce qui s'affiche | Cause | Solution |
|---|---|---|
| `required variable POSTGRES_PASSWORD is missing` | Le fichier `.env` n'existe pas | `Copy-Item .env.example .env` |
| `required variable SECRET_KEY is missing` | `SECRET_KEY=` est vide dans `.env` | Générer une clé (étape 1) et la coller |
| `error during connect` ou `Cannot connect to the Docker daemon` | Docker Desktop n'est pas démarré | Le lancer et attendre l'icône verte |
| `port is already allocated` | Le port 8000 ou 5433 est pris | Changer `API_PORT` ou `POSTGRES_PORT` dans `.env` |
| « Identifiant ou mot de passe incorrect » avec les comptes de démo | `COMPTES_DEMO` n'était pas à `true` au premier démarrage | `docker compose run --rm outils app.comptes demo` |
| Carte vide, « Aucune donnée » | Aucune donnée chargée pour la source choisie | `docker compose run --rm demo`, ou changer de source |
| Fond de carte gris | Pas d'accès Internet aux tuiles OpenStreetMap | Normal hors ligne, les positions restent affichées |
| `429` pendant une collecte | Quota OpenSky du jour épuisé | Attendre, ou utiliser un client API |
| Une modification du code n'apparaît pas | L'image n'a pas été reconstruite | `docker compose up -d --build` |
| `La migration ... a été modifiée` | Une ancienne base ne correspond plus aux fichiers SQL | `docker compose down -v` puis relancer (efface les données) |
| Page blanche en ouvrant `web/index.html` par double-clic | L'interface doit être servie par l'API | Passer par <http://localhost:8000> |
| Retour à l'écran de connexion | La session dure 60 minutes | Se reconnecter |

Les journaux aident toujours : `docker compose logs api` et `docker compose logs db`.

## Lancer les tests

Les tests utilisent une vraie base PostgreSQL, dans un schéma temporaire supprimé à la fin.

```powershell
docker compose up -d --wait db
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r api/requirements.txt
$env:PGHOST="127.0.0.1"; $env:PGPORT="5433"; $env:PGDATABASE="aerosafe"
$env:PGUSER="aerosafe"; $env:PGPASSWORD="aerosafe_local_dev"
$env:AEROSAFE_INTEGRATION="1"; $env:SECRET_KEY="cle-locale-pour-les-tests-uniquement"
python -m pytest
node --test tests/rejeu.test.mjs
```

Sans `AEROSAFE_INTEGRATION=1`, seuls les tests qui n'ont pas besoin de la base tournent.
GitHub Actions lance la suite complète à chaque push et à chaque pull request.

## Organisation du dépôt

| Dossier | Contenu | Lot | Responsable |
|---|---|---|---|
| `aerosafe/` | Validation, import, collecte OpenSky, accès aux observations | 1 | Alexandre |
| `migrations/` | Schéma de la base, un fichier par lot | 1, 3, 2 | chacun le sien |
| `regles/` | Calculs R1 à R5, moteur, alertes | 3 | Adam |
| `api/app/` | API FastAPI, comptes, jetons, contrôle des accès | 2 | Horatio |
| `web/js/carte.js`, `rejeu.js` | Carte et rejeu de trajectoire | 4 | Alexandre |
| `web/js/app.js`, `recherche.js`, `supervision.js`, `regles.js` | Connexion, recherche, alertes, seuils | 5 | Horatio |
| `web/js/graphiques.js`, `detail_alerte.js` | Courbes et détail d'une alerte | 6 | Adam |
| `data/` | Jeu de démonstration et alertes attendues | 1, 3 | Alexandre, Adam |
| `tests/`, `regles/tests/`, `api/tests/` | Tests automatiques | tous | chacun les siens |
| `docs/` | Dossier du projet, contrat d'API, fiches | tous | |

Documentation interactive de l'API : <http://localhost:8000/api/docs>.
