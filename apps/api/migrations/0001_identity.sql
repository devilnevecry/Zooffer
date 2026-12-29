CREATE TABLE city (
    id text PRIMARY KEY, ru text NOT NULL, en text NOT NULL,
    lat double precision NOT NULL CHECK (lat BETWEEN -85 AND 85),
    lon double precision NOT NULL CHECK (lon BETWEEN -180 AND 180),
    zone text NOT NULL, enabled boolean NOT NULL DEFAULT false
);
CREATE TABLE district (
    id text PRIMARY KEY, city text NOT NULL REFERENCES city,
    ru text NOT NULL, en text NOT NULL,
    lat double precision NOT NULL CHECK (lat BETWEEN -85 AND 85),
    lon double precision NOT NULL CHECK (lon BETWEEN -180 AND 180),
    UNIQUE(city,id)
);
CREATE TABLE breed (
    id text PRIMARY KEY, species text NOT NULL CHECK(species IN ('dog','cat')),
    ru text NOT NULL, en text NOT NULL,
    UNIQUE(species,id)
);

CREATE TABLE account (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    city text NOT NULL REFERENCES city,
    district text NOT NULL,
    locale text NOT NULL CHECK(locale IN ('ru','en')),
    adult_at timestamptz NOT NULL,
    role text NOT NULL DEFAULT 'owner' CHECK(role IN ('owner','moderator','reviewer','support','admin')),
    mfa bytea, last_otp bigint NOT NULL DEFAULT -1,
    suspended boolean NOT NULL DEFAULT false,
    nearby_alerts boolean NOT NULL DEFAULT false,
    notifications boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (city,district) REFERENCES district(city,id)
);
CREATE TABLE identity (
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    provider text NOT NULL CHECK(provider IN ('email','telegram')),
    subject_hash text NOT NULL, sealed bytea NOT NULL,
    linked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(provider,subject_hash), UNIQUE(account_id,provider)
);
CREATE TABLE consent (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    purpose text NOT NULL, version text NOT NULL, granted boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON consent(account_id,purpose,created_at DESC);
CREATE TABLE web_session (
    digest text PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    issued timestamptz NOT NULL DEFAULT now(),
    authenticated_at timestamptz NOT NULL DEFAULT now(),
    expires timestamptz NOT NULL,
    mfa_at timestamptz
);
CREATE INDEX ON web_session(account_id);
CREATE TABLE email_challenge (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    subject_hash text NOT NULL, digest text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), expires timestamptz NOT NULL,
    attempts smallint NOT NULL DEFAULT 0, purpose text NOT NULL CHECK(purpose IN ('login','link')),
    session_digest text REFERENCES web_session ON DELETE CASCADE
);
CREATE INDEX ON email_challenge(subject_hash,created_at DESC);
CREATE TABLE telegram_replay (digest text PRIMARY KEY, expires timestamptz NOT NULL);
CREATE TABLE rate_bucket (key text PRIMARY KEY, expires timestamptz NOT NULL, hits int NOT NULL);
CREATE INDEX ON rate_bucket(expires);
CREATE TABLE staff_audit (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor uuid, actor_role text NOT NULL, action text NOT NULL,
    target text NOT NULL, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE FUNCTION deny_history_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'immutable history';
END $$;
CREATE TRIGGER immutable_audit BEFORE UPDATE OR DELETE ON staff_audit
    FOR EACH ROW EXECUTE FUNCTION deny_history_mutation();
