"""F01 — Connexion et identité."""
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm

from app import comptes
from app.db import connexion
from app.security import connecte, create_token

router = APIRouter(prefix="/auth", tags=["Authentification"])


@router.post("/login", summary="Se connecter et recevoir un jeton")
def login(form: OAuth2PasswordRequestForm = Depends(), conn=Depends(connexion)):
    compte = comptes.authentifier(conn, form.username, form.password)
    if compte is None:
        # Même message que l'identifiant ou le mot de passe soit faux :
        # on n'indique pas à un attaquant quels comptes existent.
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Identifiant ou mot de passe incorrect",
                            headers={"WWW-Authenticate": "Bearer"})
    token = create_token(compte["username"], compte["role"])
    return {"access_token": token, "token_type": "bearer", "role": compte["role"],
            "username": compte["username"]}


@router.get("/me", summary="Qui suis-je ?")
def me(user: dict = Depends(connecte)):
    return user
