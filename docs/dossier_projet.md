# AeroSafe : dossier du projet

Ce document explique tout le projet : ce que fait l'application, qui a fait quoi, comment elle
est construite et pourquoi chaque choix a été fait. Il sert de support de révision avant la
soutenance. Les fiches par lot sont dans [donnees.md](donnees.md) et [regles.md](regles.md),
les routes dans [contrat_api.md](contrat_api.md).

## 1. Le besoin en une minute

Un opérateur veut suivre des aéronefs à partir de données publiques (OpenSky Network) et être
prévenu quand quelque chose d'anormal se produit : un avion qui ne répond plus, une position
qui n'est plus rafraîchie, une chute d'altitude, une accélération ou un virage brutal.

AeroSafe fait quatre choses :

1. **Collecter** des observations et les enregistrer proprement, sans doublon.
2. **Montrer** un aéronef : sa trajectoire sur une carte, son altitude et sa vitesse en courbes.
3. **Détecter** cinq situations anormales (règles R1 à R5) et créer des alertes explicables.
4. **Contrôler les accès** : un Utilisateur consulte, un Superviseur voit en plus les alertes et règle les seuils.

## 2. Qui fait quoi

| Membre | Lots | Ce qu'il doit savoir expliquer à l'oral |
|---|---|---|
| **Alexandre Louis** | 1 Données et Docker, 4 Carte et rejeu | Le format d'une observation, la validation, l'absence de doublon, les migrations, Docker Compose, la collecte OpenSky, la carte |
| **Adam Verley** | 3 Règles et alertes, 6 Graphiques | Les cinq règles et leurs seuils, le calcul circulaire de R5, l'unicité des alertes, les versions de seuil, le jeu étalon, les courbes |
| **Horatio Presse** | 2 API et sécurité, 5 Interface commune | Les routes, les jetons JWT, le hachage des mots de passe, la matrice des droits, la CI, la connexion, la recherche, l'écran de supervision |

Chaque lot a un relecteur, qui valide la pull request d'un autre : Horatio relit Alexandre,
Adam relit Horatio, Alexandre relit Adam. Personne ne fusionne son propre travail sans regard extérieur.

## 3. Cartographie

### 3.1 Vue d'ensemble

```mermaid
flowchart LR
    OS[(OpenSky Network)] -->|HTTPS, toutes les 30 s| COL[Collecteur<br/>aerosafe watch]
    FIC[/Fichiers JSONL<br/>jeu de démonstration/] --> IMP[Import<br/>aerosafe import]
    COL --> ST
    IMP --> ST
    subgraph Serveur [Conteneur api]
        ST[aerosafe.storage<br/>Lot 1]
        MOT[regles.moteur<br/>Lot 3]
        API[API FastAPI<br/>Lot 2]
        WEB[Fichiers web<br/>Lots 4, 5, 6]
        API --> ST
        API --> MOT
        MOT --> ST
    end
    ST <--> DB[(PostgreSQL)]
    MOT <--> DB
    NAV[Navigateur] -->|/ : interface| WEB
    NAV -->|/api + jeton JWT| API
```

Trois conteneurs au maximum : `db` (PostgreSQL), `api` (l'application) et, si on veut des
données réelles en continu, `collecteur`. Ils partagent la même image Python.

### 3.2 Les couches et leur règle

```mermaid
flowchart TB
    I[Interface web : app.js, recherche.js, supervision.js, regles.js, carte.js, graphiques.js]
    R[Routeurs de l'API : auth, systeme, aeronefs, supervision]
    M[Métier : aerosafe.observations, regles.calculs, regles.moteur]
    S[Accès aux données : aerosafe.storage, regles.depot, app.comptes]
    B[(PostgreSQL)]
    I -->|HTTP JSON| R --> M --> S --> B
    R --> S
```

La règle : une couche ne parle qu'à celle du dessous. L'interface ne connaît que l'API. Les
routeurs ne contiennent aucun SQL. Le SQL est dans trois fichiers seulement, un par lot.
Conséquence pratique : pour changer une requête, on sait où chercher, et deux membres ne
modifient jamais le même fichier.

### 3.3 Le parcours d'une alerte

```mermaid
sequenceDiagram
    participant C as Collecteur
    participant D as PostgreSQL
    participant M as Moteur de règles
    participant A as API
    participant S as Superviseur
    C->>D: enregistre les observations (sans doublon)
    C->>M: évaluer la source
    M->>D: lit observations et seuils
    M->>M: applique R1 à R5
    M->>D: enregistre les alertes (clé unique)
    S->>A: GET /api/alerts (jeton superviseur)
    A->>D: lit les alertes
    A-->>S: liste, puis détail avec observations d'origine
    S->>A: PATCH /api/rules/R4 (nouveau seuil)
    A->>D: version + 1, historique conservé
```

### 3.4 Les données

```mermaid
erDiagram
    aeronef ||--o{ observation : "a"
    aeronef ||--o{ alerte : "concerne"
    regle ||--o{ regle_version : "historique"
    regle ||--o{ alerte : "déclenche"
    alerte ||--|{ alerte_observation : "s'appuie sur"
    observation ||--o{ alerte_observation : ""
    aeronef { text icao24 PK }
    observation { bigint id PK
        text fingerprint UK
        text source
        timestamptz last_contact
        timestamptz position_time
        float latitude_deg
        float longitude_deg
        float baro_altitude_m
        float velocity_mps
        float true_track_deg }
    regle { text code PK
        float threshold
        text unit
        int version }
    alerte { bigint id PK
        text dedup_key UK
        text rule_code
        int rule_version
        float observed_value
        float threshold
        timestamptz triggered_at }
    compte { bigint id PK
        text username UK
        text password_hash
        text role }
```

### 3.5 Les deux profils

```mermaid
flowchart LR
    U((Utilisateur)) --> F1[Se connecter]
    U --> F2[Rechercher un aéronef]
    U --> F3[Consulter les observations d'une période]
    U --> F4[Voir et rejouer la trajectoire]
    U --> F5[Voir les courbes et statistiques]
    SV((Superviseur)) --> F1
    SV --> F2
    SV --> F3
    SV --> F4
    SV --> F5
    SV --> F7[Consulter et filtrer les alertes]
    SV --> F8[Modifier les seuils]
    SV --> F6[Relancer l'analyse]
```

Le Superviseur peut tout ce que peut l'Utilisateur, plus la supervision.

## 4. Les choix techniques et leur raison

| Choix | Pourquoi | Ce qu'on a écarté |
|---|---|---|
| **Python 3.12** | Langage connu de toute l'équipe, bibliothèque standard suffisante pour la validation et la collecte | |
| **PostgreSQL** | Contraintes d'unicité et de validité vérifiées par la base elle-même, types date avec fuseau, transactions | SQLite : plus simple, mais pas d'accès concurrent propre entre le collecteur et l'API |
| **psycopg 3 sans ORM** | Le SQL reste lisible et explicable ligne par ligne à l'oral. Le projet a six tables | SQLAlchemy : une couche de plus à apprendre et à justifier |
| **FastAPI** | Validation automatique des paramètres, documentation interactive générée (`/api/docs`), système de dépendances pratique pour les droits | Flask : il aurait fallu écrire la validation et la documentation à la main |
| **JWT signé HS256** | Le serveur ne garde aucune session en mémoire : il vérifie la signature et lit le rôle dans le jeton | Sessions côté serveur : un état à stocker et à nettoyer |
| **bcrypt** | Hachage lent et salé, conçu pour les mots de passe | SHA-256 seul : trop rapide, donc cassable par essais massifs |
| **JavaScript sans framework** | Trois écrans : un framework aurait ajouté une étape de compilation et un outillage à expliquer | React ou Vue |
| **Leaflet et Chart.js copiés dans le dépôt** | La démonstration doit marcher sans Internet le jour de la soutenance | Un chargement par CDN |
| **Un seul serveur pour l'API et l'interface** | Une adresse, pas de configuration CORS, une commande pour tout lancer | Deux serveurs séparés |
| **Docker Compose** | Tout le monde a la même base, la même version de Python, et l'installation tient en une commande | Installer PostgreSQL à la main sur chaque poste |
| **GitHub Actions** | Les tests tournent à chaque push sur une vraie base : une régression se voit avant la fusion | |

## 5. La sécurité, concrètement

- **Mots de passe** : seule l'empreinte bcrypt est en base. Un test vérifie qu'aucun mot de passe en clair n'y figure.
- **Même réponse pour un compte inconnu et un mauvais mot de passe** : on n'aide pas à deviner quels identifiants existent. Le temps de réponse est aussi égalisé par un hachage factice.
- **Jeton** : signé avec `SECRET_KEY`, valable 60 minutes, gardé dans `sessionStorage` (il disparaît à la fermeture de l'onglet). Un jeton modifié, expiré ou signé avec une autre clé est refusé (trois tests).
- **Le contrôle des droits est dans l'API, pas dans l'interface.** L'interface masque les onglets du Superviseur par confort, mais un Utilisateur qui appelle directement `/api/alerts` reçoit 403. La dépendance `superviseur` est posée sur tout le routeur de supervision : une route ajoutée dans ce fichier est protégée d'office.
- **Un test garde-fou** parcourt toutes les routes déclarées et échoue si l'une d'elles n'a pas de test d'accès.
- **Injection SQL** : toutes les requêtes sont paramétrées. **Injection HTML** : l'interface écrit les données avec `textContent`, jamais avec `innerHTML`.
- **Secrets** : `.env` est ignoré par Git. Le dépôt ne contient que `.env.example`, sans clé.
- **Ports** : la base et l'API n'écoutent que sur `127.0.0.1`.

Limites connues, à dire si on nous le demande : pas de HTTPS (application locale), pas de
limitation du nombre d'essais de connexion, pas de révocation d'un jeton avant son expiration,
comptes de démonstration aux mots de passe publics.

## 6. Les tests

| Niveau | Où | Nombre | Ce qu'ils prouvent |
|---|---|---|---|
| Unitaires données | `tests/test_observations.py`, `tests/test_opensky.py` | 41 avec la ligne suivante | Validation, conversion OpenSky, cas limites |
| Intégration base | `tests/test_postgres.py` | | Import sans doublon, migrations, requêtes |
| Unitaires règles | `regles/tests/test_calculs.py` | 38 avec la ligne suivante | Chaque règle, valeur au seuil, valeur absente |
| Moteur sur jeu étalon | `regles/tests/test_moteur.py` | | Les 9 alertes attendues, ni plus ni moins |
| API | `api/tests/` | 53 | Connexion, matrice des droits, chaque route, moins de 3 s |
| JavaScript | `tests/rejeu.test.mjs` | 6 | L'horloge du rejeu |

Total : 132 tests Python et 6 tests JavaScript. Les tests d'API tournent sur PostgreSQL, dans
un schéma temporaire créé puis supprimé : ils ne touchent jamais les vraies données.

Ce qui n'est **pas** testé automatiquement : l'affichage dans le navigateur (vérifié à la
main avec les deux profils) et la collecte réelle auprès d'OpenSky (elle dépend d'un service extérieur).

## 7. Le jeu de démonstration

Douze aéronefs fictifs, trente minutes de vol le 20 novembre 2026, 2 059 observations.
Chacun illustre un cas précis :

| Aéronef | Ce qu'il montre | Alerte attendue |
|---|---|---|
| `e00001` NORM01, `e00002` NORM02 | Vol normal, dont trois altitudes absentes | aucune |
| `e00003` CTC01 | Plus aucun contact pendant 12 minutes | R1 |
| `e00005` POS01 | Contact maintenu, position figée | R2 |
| `e00007` NOPOS | Jamais de position valide | R2 |
| `e00008` ALT01 | 400 m perdus en 10 s | R3 |
| `e00009` VIT01 | 80 m/s gagnés en 10 s | R4 |
| `e0000a` CAP01 | De 359° à 120° en 10 s | R5 |
| `e0000c` MULTI | Les trois à la fois | R3, R4, R5 |
| `e00004` CTC02, `e00006` POS02, `e0000b` SOL01 | Valeurs exactement au seuil, et roulage au sol sous 30 m/s | aucune |

Neuf alertes au total. Si le moteur en produit huit ou dix, un test échoue.

## 8. Travailler à trois sur GitHub

- Personne ne pousse directement sur `main` : c’est la règle de l’équipe.
- Une branche par lot (`alexandre/...`, `adam/...`, `horatio/...`), une pull request, une relecture, des tests verts, puis la fusion.
- Les lots se touchent par trois contrats écrits : le format d'une observation, les fonctions de `aerosafe.storage` et le contrat d'API. Tant qu'un contrat ne change pas, chacun avance sans gêner les autres.
- L'interface charge la carte et les graphiques comme des modules optionnels : si le lot 4 ou 6 n'est pas encore fusionné, l'écran l'indique au lieu de planter.

## 9. Limites et suites possibles

- Les seuils par défaut sont raisonnables mais **non validés par un expert** : à confirmer avec l'enseignante.
- OpenSky limite le nombre de requêtes par jour : la collecte continue sur une petite zone tient dans le quota d'un compte gratuit, pas une couverture nationale.
- Pas de notification en temps réel : l'écran se met à jour quand on le recharge ou qu'on change de sélection.
- Pas de gestion des comptes dans l'interface : ils se créent en ligne de commande.
- Une application en ligne demanderait HTTPS, une limitation des essais de connexion et des sauvegardes de la base.

## 10. Questions probables à la soutenance

| Question | Réponse courte |
|---|---|
| Pourquoi ne pas avoir utilisé un ORM ? | Six tables, des requêtes simples : le SQL direct est plus court et chacun peut expliquer ce qui s'exécute |
| Que se passe-t-il si OpenSky est en panne ? | Le collecteur réutilise la dernière réponse en cache, marquée comme telle, et l'écran affiche « Données enregistrées » |
| Comment évitez-vous les doublons ? | Une empreinte SHA-256 par observation et une clé unique par alerte, toutes deux avec contrainte d'unicité en base |
| Un Utilisateur peut-il voir les alertes en trichant ? | Non : l'API vérifie le rôle contenu dans le jeton signé et répond 403. C'est testé route par route |
| Pourquoi une valeur absente n'est pas 0 ? | 0 est une vraie mesure. Un 0 inventé créerait une fausse chute d'altitude et donc une fausse alerte |
| Que devient une alerte quand on change le seuil ? | Elle garde le seuil et la version qui l'ont déclenchée. Le nouveau seuil ne s'applique qu'aux analyses suivantes |
| Pourquoi R1 n'utilise pas l'heure actuelle ? | Avec l'heure du poste, un jeu enregistré déclencherait R1 pour tous les avions. On compare au contact le plus récent de la source |
| Comment savez-vous que le moteur est juste ? | Le jeu étalon a un résultat connu d'avance, cas limites compris, et un test compare les deux |
