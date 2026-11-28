-- Lot 3 (Adam Verley) : règles métier R1 à R5 et alertes.
-- Les noms de colonnes suivent la convention de 001_initial.sql (anglais, unité en suffixe).

CREATE TABLE regle (
    code text PRIMARY KEY CHECK (code ~ '^R[1-5]$'),
    name text NOT NULL,
    description text NOT NULL,
    threshold double precision NOT NULL CHECK (threshold > 0),
    unit text NOT NULL,
    parameters jsonb NOT NULL DEFAULT '{}'::jsonb,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    updated_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Historique : une ligne par version d'une règle. Modifier un seuil ajoute une ligne,
-- les anciennes versions restent consultables.
CREATE TABLE regle_version (
    code text NOT NULL REFERENCES regle(code),
    version integer NOT NULL,
    threshold double precision NOT NULL,
    parameters jsonb NOT NULL,
    valid_from timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (code, version)
);

CREATE TABLE alerte (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    -- Clé d'unicité : règle + aéronef + observations à l'origine du calcul.
    -- Rejouer les mêmes données ne peut donc pas créer deux fois la même alerte.
    dedup_key text NOT NULL UNIQUE,
    icao24 text NOT NULL REFERENCES aeronef(icao24),
    callsign text,
    source text NOT NULL CHECK (source IN ('synthetic', 'opensky')),
    rule_code text NOT NULL REFERENCES regle(code),
    rule_version integer NOT NULL,
    triggered_at timestamptz NOT NULL,
    observed_value double precision,
    threshold double precision NOT NULL,
    unit text NOT NULL,
    message text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (rule_code, rule_version) REFERENCES regle_version(code, version)
);

-- Traçabilité : les observations qui ont provoqué chaque alerte.
CREATE TABLE alerte_observation (
    alerte_id bigint NOT NULL REFERENCES alerte(id) ON DELETE CASCADE,
    observation_id bigint NOT NULL REFERENCES observation(id) ON DELETE CASCADE,
    PRIMARY KEY (alerte_id, observation_id)
);

CREATE INDEX alerte_recentes_idx ON alerte (source, triggered_at DESC, id DESC);
CREATE INDEX alerte_aeronef_idx ON alerte (icao24, source, triggered_at);

INSERT INTO regle (code, name, description, threshold, unit, parameters) VALUES
    ('R1', 'Contact perdu',
     'Délai trop important depuis le dernier contact reçu de l''aéronef.',
     300, 's', '{"fenetre_max_s": 3600}'),
    ('R2', 'Position ancienne',
     'L''aéronef est encore en contact, mais sa dernière position valide est trop ancienne.',
     60, 's', '{}'),
    ('R3', 'Variation d''altitude',
     'Taux de variation d''altitude trop élevé entre deux observations valides consécutives.',
     25, 'm/s', '{"intervalle_max_s": 60}'),
    ('R4', 'Variation de vitesse',
     'Accélération ou décélération trop forte entre deux observations valides consécutives.',
     5, 'm/s²', '{"intervalle_max_s": 60}'),
    ('R5', 'Changement de direction',
     'Changement de route trop important entre deux observations valides consécutives (écart circulaire).',
     90, '°', '{"intervalle_max_s": 30, "vitesse_min_mps": 30}');

INSERT INTO regle_version (code, version, threshold, parameters)
    SELECT code, version, threshold, parameters FROM regle;
