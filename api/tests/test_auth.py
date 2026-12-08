"""F01 — Connexion, jetons et identité."""
from app.security import create_token


def test_connexion_des_deux_profils(client):
    for identifiant in ("utilisateur", "superviseur"):
        reponse = client.post("/api/auth/login", data={"username": identifiant, "password": identifiant + "123"})
        assert reponse.status_code == 200
        corps = reponse.json()
        assert corps["role"] == identifiant and corps["token_type"] == "bearer" and corps["access_token"]


def test_identifiant_insensible_a_la_casse(client):
    reponse = client.post("/api/auth/login", data={"username": " Superviseur ", "password": "superviseur123"})
    assert reponse.status_code == 200


def test_mauvais_mot_de_passe_et_compte_inconnu_donnent_la_meme_reponse(client):
    faux = client.post("/api/auth/login", data={"username": "utilisateur", "password": "faux"})
    inconnu = client.post("/api/auth/login", data={"username": "personne", "password": "faux"})
    assert faux.status_code == inconnu.status_code == 401
    assert faux.json() == inconnu.json() == {"detail": "Identifiant ou mot de passe incorrect"}


def test_qui_suis_je(client, utilisateur, superviseur):
    assert client.get("/api/auth/me", headers=utilisateur).json() == {"username": "utilisateur", "role": "utilisateur"}
    assert client.get("/api/auth/me", headers=superviseur).json()["role"] == "superviseur"


def test_sans_jeton_ou_jeton_faux(client):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nimportequoi"}).status_code == 401


def test_jeton_expire(client):
    expire = create_token("superviseur", "superviseur", minutes=-1)
    reponse = client.get("/api/alerts", headers={"Authorization": "Bearer " + expire})
    assert reponse.status_code == 401


def test_jeton_signe_avec_une_autre_cle(client):
    import jwt
    faux = jwt.encode({"sub": "utilisateur", "role": "superviseur"}, "une-autre-cle-de-32-caracteres-xx", algorithm="HS256")
    assert client.get("/api/alerts", headers={"Authorization": "Bearer " + faux}).status_code == 401


def test_le_mot_de_passe_n_est_pas_stocke_en_clair(base):
    from aerosafe import storage
    with storage.connect() as conn:
        empreintes = [ligne[0] for ligne in conn.execute("SELECT password_hash FROM compte").fetchall()]
    assert len(empreintes) == 2
    assert all(empreinte.startswith("$2") and "123" not in empreinte for empreinte in empreintes)


def test_sante_sans_authentification(client):
    assert client.get("/api/health").json() == {"status": "ok"}
