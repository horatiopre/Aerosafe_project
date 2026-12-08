"""Sécurité de l'API : empreintes de mots de passe, jetons JWT et contrôle des rôles."""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer

from app.config import settings

ROLES = ("utilisateur", "superviseur")
ALGORITHME = "HS256"
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


# Empreinte factice : pour un identifiant inconnu on vérifie quand même un mot de
# passe, afin que la réponse prenne le même temps que pour un compte existant.
EMPREINTE_FACTICE = hash_password("compte-inexistant")


def create_token(username: str, role: str, minutes: int | None = None) -> str:
    duree = settings.token_minutes if minutes is None else minutes
    payload = {
        "sub": username,
        "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=duree),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHME)


def get_current_user(token: str = Depends(oauth2_scheme)) -> dict:
    """Lit le jeton envoyé par le client. Jeton absent, faux ou expiré : 401."""
    try:
        data = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHME])
        username, role = data["sub"], data["role"]
    except (jwt.PyJWTError, KeyError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré",
                            headers={"WWW-Authenticate": "Bearer"})
    if role not in ROLES:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré",
                            headers={"WWW-Authenticate": "Bearer"})
    return {"username": username, "role": role}


def require_role(*roles: str):
    """Dépendance FastAPI : n'accepte que les rôles cités. Rôle insuffisant : 403.

    Le contrôle est fait ici, côté serveur, sur chaque route protégée. Masquer un
    bouton dans l'interface ne protège rien : l'API peut être appelée directement.
    """
    def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Accès non autorisé pour ce profil")
        return user

    return checker


# Les deux niveaux d'accès du cahier des charges.
connecte = require_role("utilisateur", "superviseur")
superviseur = require_role("superviseur")
