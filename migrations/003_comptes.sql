-- Lot 2 (Horatio Presse) : comptes et rôles.
-- Le mot de passe n'est jamais stocké : seule son empreinte bcrypt l'est.

CREATE TABLE compte (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9_.-]{3,32}$'),
    password_hash text NOT NULL,
    role text NOT NULL CHECK (role IN ('utilisateur', 'superviseur')),
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);
