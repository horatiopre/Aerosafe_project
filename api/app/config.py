"""Configuration de l'API, lue dans les variables d'environnement (ou un fichier .env)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Clé qui signe les jetons JWT. Obligatoire, jamais écrite dans le code ni sur GitHub.
    secret_key: str
    # Durée de validité d'un jeton après la connexion.
    token_minutes: int = 60
    # Crée les comptes de démonstration au démarrage si la table est vide.
    comptes_demo: bool = False

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
