-- Immutable commercial terms and append-only settlement evidence. Provider identifiers
-- are keyed digests. Telegram charge IDs needed for a refund remain sealed at rest.
CREATE TABLE invoice_intent (
    id uuid PRIMARY KEY, account_id uuid REFERENCES account ON DELETE SET NULL,
    payer text NOT NULL, payload text NOT NULL UNIQUE,
    mode text NOT NULL CHECK(mode IN ('simulated','telegram')), network text NOT NULL CHECK(network IN ('sandbox','live')),
    sku text NOT NULL CHECK(sku='plus_30d'), amount integer NOT NULL CHECK(amount BETWEEN 1 AND 10000),
    currency text NOT NULL CHECK(currency='XTR'), days integer NOT NULL CHECK(days=30),
    terms text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), expires timestamptz NOT NULL,
    status text NOT NULL CHECK(status IN ('open','prechecked','uncertain','paid','refunded','cancelled','expired')),
    link bytea, precheck text UNIQUE, prechecked_at timestamptz, paused boolean NOT NULL DEFAULT false
);
CREATE INDEX ON invoice_intent(account_id, created_at DESC);
CREATE UNIQUE INDEX one_invoice ON invoice_intent(account_id) WHERE status IN ('open','prechecked','uncertain');
CREATE FUNCTION protect_invoice() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP='DELETE' THEN RAISE EXCEPTION 'immutable invoice'; END IF;
    IF (NEW.id,NEW.payer,NEW.payload,NEW.mode,NEW.network,NEW.sku,NEW.amount,NEW.currency,NEW.days,NEW.terms,NEW.created_at,NEW.expires)
       IS DISTINCT FROM (OLD.id,OLD.payer,OLD.payload,OLD.mode,OLD.network,OLD.sku,OLD.amount,OLD.currency,OLD.days,OLD.terms,OLD.created_at,OLD.expires)
       OR (NEW.account_id IS NOT NULL AND NEW.account_id IS DISTINCT FROM OLD.account_id)
       OR (OLD.status='refunded' AND NEW.status<>'refunded') THEN
        RAISE EXCEPTION 'immutable invoice';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER snapshot BEFORE UPDATE OR DELETE ON invoice_intent FOR EACH ROW EXECUTE FUNCTION protect_invoice();
CREATE TABLE star_event (
    event_key text PRIMARY KEY, kind text NOT NULL, fingerprint text NOT NULL,
    outcome text NOT NULL, invoice_id uuid REFERENCES invoice_intent, charge_hash text,
    amount bigint, currency text, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON star_event(charge_hash);
CREATE TRIGGER immutable_event BEFORE UPDATE OR DELETE ON star_event FOR EACH ROW EXECUTE FUNCTION deny_history_mutation();
CREATE TABLE star_payment (
    charge_hash text PRIMARY KEY, invoice_id uuid UNIQUE NOT NULL REFERENCES invoice_intent,
    sealed_charge bytea NOT NULL, paid_at timestamptz NOT NULL, valid_until timestamptz NOT NULL,
    event_key text UNIQUE NOT NULL REFERENCES star_event
);
CREATE TRIGGER immutable_payment BEFORE UPDATE OR DELETE ON star_payment FOR EACH ROW EXECUTE FUNCTION deny_history_mutation();
-- Refunds can precede payment receipts. Unknown refunds leave a tombstone as well.
CREATE TABLE star_refund (
    charge_hash text PRIMARY KEY, invoice_id uuid REFERENCES invoice_intent, event_key text UNIQUE NOT NULL REFERENCES star_event,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER immutable_refund BEFORE UPDATE OR DELETE ON star_refund FOR EACH ROW EXECUTE FUNCTION deny_history_mutation();
CREATE TABLE payment_issue (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(), event_key text NOT NULL REFERENCES star_event,
    reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    resolved_at timestamptz,resolution text, UNIQUE(event_key,reason)
);
CREATE TABLE pay_support (
    id uuid PRIMARY KEY, account_id uuid REFERENCES account ON DELETE SET NULL, invoice_id uuid REFERENCES invoice_intent,
    sealed bytea NOT NULL, reply bytea, status text NOT NULL CHECK(status IN ('open','prepared','uncertain','refunded','resolved')),
    prepared_by uuid, submitted_by uuid, submitted_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK(submitted_by IS NULL OR (prepared_by IS NOT NULL AND submitted_by<>prepared_by))
);
CREATE INDEX ON pay_support(account_id,updated_at DESC);
CREATE UNIQUE INDEX single_refund_request ON pay_support(invoice_id) WHERE status IN ('prepared','uncertain','refunded');
CREATE TABLE saved_filter (
    id uuid PRIMARY KEY, account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE, pet_id uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    goal text NOT NULL CHECK(goal IN ('friendship','breeding')), name text NOT NULL,
    breed text REFERENCES breed, size text CHECK(size IN ('small','medium','large')), local boolean NOT NULL,
    UNIQUE(pet_id,goal,name)
);
