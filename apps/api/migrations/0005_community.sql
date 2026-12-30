CREATE TABLE community (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    breed text REFERENCES breed, private boolean NOT NULL
);
CREATE TABLE membership (
    id uuid UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    community_id uuid NOT NULL REFERENCES community ON DELETE CASCADE,
    member uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    active boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(community_id,member)
);
CREATE INDEX ON membership(member);
CREATE TABLE post (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    pet_id uuid REFERENCES pet ON DELETE SET NULL,
    group_id uuid REFERENCES community ON DELETE CASCADE,
    category text NOT NULL CHECK(category IN ('post','question','story')),
    expires timestamptz,
    CHECK((category='story')=(expires IS NOT NULL))
);
CREATE INDEX ON post(group_id);
CREATE TABLE comment (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    post_id uuid NOT NULL REFERENCES post ON DELETE CASCADE
);
CREATE INDEX ON comment(post_id);
CREATE TABLE reaction (
    post_id uuid NOT NULL REFERENCES post ON DELETE CASCADE,
    actor uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(post_id,actor)
);
CREATE TABLE follow (
    follower uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    target uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(follower,target), CHECK(follower<>target)
);
-- Remove publication shells as well when a parent is erased.
CREATE FUNCTION remove_shell() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    DELETE FROM publication WHERE id=OLD.id;
    RETURN NULL;
END $$;
CREATE TRIGGER comment_deleted AFTER DELETE ON comment FOR EACH ROW EXECUTE FUNCTION remove_shell();
CREATE TRIGGER post_deleted AFTER DELETE ON post FOR EACH ROW EXECUTE FUNCTION remove_shell();

CREATE FUNCTION visible_group(g uuid,viewer uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM community c JOIN publication pub ON c.id=pub.id JOIN account a ON a.id=pub.owner_id
    JOIN account u ON u.id=viewer WHERE c.id=g AND a.city=u.city AND NOT a.suspended AND pub.state='published'
    AND NOT blocked(a.id,u.id) AND (NOT c.private OR EXISTS (
      SELECT 1 FROM membership WHERE community_id=g AND member=viewer AND active))
  )
$$;
CREATE FUNCTION visible_post(post_key uuid,viewer uuid) RETURNS boolean LANGUAGE sql STABLE AS $$
  SELECT EXISTS (
    SELECT 1 FROM post p JOIN publication pub ON p.id=pub.id JOIN account a ON a.id=pub.owner_id
    JOIN account u ON u.id=viewer WHERE p.id=post_key AND a.city=u.city AND NOT a.suspended
    AND NOT blocked(a.id,u.id) AND (p.expires IS NULL OR p.expires>now())
    AND (pub.state='published' OR pub.owner_id=viewer)
    AND (p.group_id IS NULL OR visible_group(p.group_id,viewer))
  )
$$;
CREATE FUNCTION alert_comment() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.kind='comment' AND NEW.state='published' AND OLD.state='pending' THEN
        INSERT INTO notice(account_id,sender,kind,target,event)
        SELECT a.id,NEW.owner_id,'comment',p.id,NEW.id FROM comment c JOIN publication p ON p.id=c.post_id
        JOIN account a ON a.id=p.owner_id WHERE c.id=NEW.id AND p.owner_id<>NEW.owner_id
        AND a.notifications AND NOT blocked(NEW.owner_id,p.owner_id) AND visible_post(p.id,p.owner_id)
        ON CONFLICT DO NOTHING;
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER on_comment AFTER UPDATE ON publication FOR EACH ROW EXECUTE FUNCTION alert_comment();
