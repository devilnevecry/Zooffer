-- A listing is visible after an operator check AND an independent publication review.
CREATE TABLE listing (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    district text NOT NULL REFERENCES district,
    category text NOT NULL CHECK(category IN ('grooming','training','sitting','veterinary','shelter','care','gear','food')),
    organization text NOT NULL, details text NOT NULL, available boolean NOT NULL DEFAULT true,
    verified_by uuid REFERENCES account ON DELETE SET NULL, verified_until timestamptz,
    check_ref text, revoked_at timestamptz,
    CHECK ((verified_until IS NULL)=(check_ref IS NULL))
);
CREATE INDEX ON listing(district,category);
CREATE TABLE service_request (
    id uuid PRIMARY KEY,
    listing_id uuid NOT NULL REFERENCES listing ON DELETE CASCADE,
    provider uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    requester uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    channel text NOT NULL CHECK(channel IN ('app','onsite')),
    slot timestamptz, sealed bytea NOT NULL,
    state text NOT NULL DEFAULT 'requested' CHECK(state IN ('requested','accepted','declined','cancelled','performed','completed')),
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (provider<>requester), FOREIGN KEY(listing_id,provider) REFERENCES publication(id,owner_id) ON DELETE CASCADE
);
-- Each service reserves a half-hour slot per operator, even across multiple profiles.
CREATE UNIQUE INDEX provider_slot ON service_request(provider,slot) WHERE slot IS NOT NULL AND state IN ('accepted','performed','completed');
CREATE UNIQUE INDEX open_request ON service_request(listing_id,requester) WHERE state IN ('requested','accepted','performed');
CREATE INDEX ON service_request(provider,updated_at);
CREATE INDEX ON service_request(requester,updated_at);
CREATE TABLE request_note (
    id uuid PRIMARY KEY, request_id uuid NOT NULL REFERENCES service_request ON DELETE CASCADE,
    sender uuid NOT NULL REFERENCES account ON DELETE CASCADE, sealed bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ON request_note(request_id,created_at DESC);
CREATE TABLE service_review (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    request_id uuid NOT NULL UNIQUE REFERENCES service_request ON DELETE CASCADE
);
CREATE TRIGGER service_review_deleted AFTER DELETE ON service_review FOR EACH ROW EXECUTE FUNCTION remove_shell();
CREATE FUNCTION cancel_requests() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_TABLE_NAME='publication' THEN
        IF NEW.kind IN ('service','shelter','product') AND NEW.state='closed' THEN
            UPDATE service_request SET state='cancelled',updated_at=now()
              WHERE listing_id=NEW.id AND state IN ('requested','accepted','performed');
        END IF;
    ELSE
        UPDATE service_request SET state='cancelled',updated_at=now()
          WHERE (provider,requester) IN ((NEW.owner_id,NEW.target_id),(NEW.target_id,NEW.owner_id))
            AND state IN ('requested','accepted','performed');
        DELETE FROM rsvp r USING publication p WHERE p.id=r.walk_id AND
          (p.owner_id,r.account_id) IN ((NEW.owner_id,NEW.target_id),(NEW.target_id,NEW.owner_id));
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER listing_closed AFTER UPDATE ON publication FOR EACH ROW EXECUTE FUNCTION cancel_requests();
CREATE TRIGGER provider_block AFTER INSERT ON block FOR EACH ROW EXECUTE FUNCTION cancel_requests();
