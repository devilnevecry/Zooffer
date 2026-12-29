CREATE TABLE vote (
    source uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    target uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    goal text NOT NULL CHECK (goal IN ('friendship','breeding')),
    liked boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(source,target,goal), CHECK(source<>target)
);
CREATE INDEX ON vote(target,source);
CREATE TABLE introduction (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    low uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    high uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    goal text NOT NULL CHECK(goal IN ('friendship','breeding')),
    created_at timestamptz NOT NULL DEFAULT now(),
    closed_at timestamptz,
    CHECK(low<high)
);
CREATE UNIQUE INDEX one_active ON introduction(low,high,goal) WHERE closed_at IS NULL;
CREATE INDEX ON introduction(high,created_at DESC);
CREATE INDEX ON introduction(low,created_at DESC);
CREATE TABLE message (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation uuid NOT NULL REFERENCES introduction ON DELETE CASCADE,
    sender uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    client_id uuid NOT NULL, body text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(sender,client_id)
);
CREATE INDEX ON message(conversation,created_at DESC,id DESC);
CREATE TABLE read_cursor (
    conversation uuid NOT NULL REFERENCES introduction ON DELETE CASCADE,
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    seen timestamptz NOT NULL, PRIMARY KEY(conversation,account_id)
);
CREATE TABLE document_share (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation uuid NOT NULL REFERENCES introduction ON DELETE CASCADE,
    media_id uuid NOT NULL REFERENCES media ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires timestamptz NOT NULL,
    UNIQUE(conversation,media_id)
);
ALTER TABLE block ADD COLUMN id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE;
CREATE TABLE report (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    subject uuid REFERENCES account ON DELETE SET NULL,
    target uuid NOT NULL, kind text NOT NULL,
    reason text NOT NULL, excerpt text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz,
    decision text, outcome text CHECK(outcome IN ('dismiss','hide','suspend')),
    CHECK(reporter<>subject)
);
CREATE UNIQUE INDEX one_pending_report ON report(reporter,target) WHERE resolved_at IS NULL;
CREATE INDEX ON report(created_at) WHERE resolved_at IS NULL;
CREATE TABLE notice (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    sender uuid REFERENCES account ON DELETE CASCADE,
    kind text NOT NULL, target uuid NOT NULL, event uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp(), seen_at timestamptz,
    UNIQUE(account_id,kind,event)
);
CREATE INDEX ON notice(account_id,created_at DESC);

-- Revisions and consent changes invalidate invitations even after subsequent reapproval.
CREATE FUNCTION reset_pet_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.kind='pet' AND (OLD.revision<>NEW.revision OR
            (OLD.state='published' AND NEW.state<>'published')) THEN
        DELETE FROM vote WHERE source=NEW.id OR target=NEW.id;
        UPDATE introduction SET closed_at=now() WHERE closed_at IS NULL AND NEW.id IN (low,high);
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER pet_revision AFTER UPDATE ON publication FOR EACH ROW EXECUTE FUNCTION reset_pet_scope();

CREATE FUNCTION reset_proof_scope() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status='verified' THEN
        DELETE FROM vote WHERE goal='breeding' AND OLD.pet_id IN (source,target);
        UPDATE introduction SET closed_at=now() WHERE closed_at IS NULL AND goal='breeding' AND OLD.pet_id IN (low,high);
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER proof_revision AFTER UPDATE OR DELETE ON proof FOR EACH ROW EXECUTE FUNCTION reset_proof_scope();
