CREATE TABLE local_item (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    district text NOT NULL REFERENCES district, starts timestamptz NOT NULL,
    ends timestamptz NOT NULL CHECK(ends>starts), capacity int CHECK(capacity BETWEEN 2 AND 40),
    species text CHECK(species IN ('dog','cat')),
    lost_kind text CHECK(lost_kind IN ('missing','found')),
    alerts boolean NOT NULL DEFAULT false, shared boolean NOT NULL DEFAULT false,
    closed_at timestamptz, outcome text CHECK(outcome IN ('home','closed','cancelled')),
    CHECK ((species IS NULL)=(lost_kind IS NULL)),
    CHECK ((lost_kind IS NOT NULL) OR (NOT alerts AND NOT shared))
);
CREATE INDEX ON local_item(district,ends);
CREATE TABLE rsvp (
    walk_id uuid NOT NULL REFERENCES local_item ON DELETE CASCADE,
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(walk_id,account_id)
);
CREATE TABLE sighting (
    id uuid PRIMARY KEY,
    report_id uuid NOT NULL REFERENCES local_item ON DELETE CASCADE,
    witness uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    district text NOT NULL REFERENCES district,
    seen_at timestamptz NOT NULL, sealed bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON sighting(report_id,created_at);
CREATE FUNCTION lost_alerts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.kind='lost' AND NEW.state='published' AND OLD.state='pending' THEN
        INSERT INTO notice(account_id,sender,kind,target,event)
        SELECT a.id,NEW.owner_id,'lost',NEW.id,NEW.id FROM local_item l
        JOIN account a ON a.district=l.district WHERE l.id=NEW.id AND l.alerts AND l.ends>now()
        AND a.id<>NEW.owner_id AND NOT a.suspended AND a.nearby_alerts AND NOT blocked(NEW.owner_id,a.id)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER broadcast_lost AFTER UPDATE ON publication FOR EACH ROW EXECUTE FUNCTION lost_alerts();
