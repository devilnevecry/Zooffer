CREATE TABLE media (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    purpose text NOT NULL CHECK(purpose IN ('photo','proof','vault')),
    sealed bytea NOT NULL,
    checksum text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE(id,owner_id)
);
CREATE INDEX ON media(owner_id,created_at DESC);
CREATE TABLE publication (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    kind text NOT NULL CHECK(kind IN ('pet','post','story','comment','group','walk','lost','service','shelter','product','place','hazard','review')),
    state text NOT NULL CHECK(state IN ('private','pending','published','rejected','closed')),
    title text NOT NULL DEFAULT '', body text NOT NULL DEFAULT '',
    media_id uuid, revision integer NOT NULL DEFAULT 1,
    reason text, created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(), reviewed_at timestamptz,
    FOREIGN KEY(media_id,owner_id) REFERENCES media(id,owner_id),
    UNIQUE (id,owner_id)
);
CREATE INDEX ON publication(kind,state,created_at DESC,id DESC);
CREATE INDEX ON publication(owner_id,kind);
CREATE INDEX ON publication(updated_at) WHERE state='pending';
CREATE TABLE pet (
    id uuid PRIMARY KEY REFERENCES publication ON DELETE CASCADE,
    species text NOT NULL, breed text NOT NULL,
    sex text NOT NULL CHECK(sex IN ('male','female','unknown')),
    born date NOT NULL, intact boolean NOT NULL, friendship boolean NOT NULL,
    breeding boolean NOT NULL, size text NOT NULL CHECK(size IN ('small','medium','large')),
    FOREIGN KEY(species,breed) REFERENCES breed(species,id)
);
CREATE TABLE welfare_policy (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    breed text NOT NULL REFERENCES breed, version text NOT NULL,
    min_months integer NOT NULL CHECK(min_months>0),
    max_months integer NOT NULL CHECK(max_months>=min_months),
    required_checks text[] NOT NULL CHECK(cardinality(required_checks)>0),
    approval text NOT NULL, approved_at timestamptz NOT NULL DEFAULT now(),
    expires timestamptz NOT NULL, revoked_at timestamptz,
    UNIQUE(breed,version)
);
CREATE UNIQUE INDEX current_welfare ON welfare_policy(breed) WHERE revoked_at IS NULL;
CREATE TABLE proof (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    pet_id uuid NOT NULL REFERENCES pet ON DELETE CASCADE,
    media_id uuid NOT NULL REFERENCES media ON DELETE CASCADE,
    policy_id uuid NOT NULL REFERENCES welfare_policy,
    status text NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','verified','rejected','revoked')),
    revision int NOT NULL,
    lineage_hashes text[] NOT NULL DEFAULT '{}', checks text[] NOT NULL DEFAULT '{}',
    reviewed_at timestamptz, expires timestamptz, reason text,
    created_at timestamptz NOT NULL DEFAULT now(),
    CHECK(status<>'verified' OR (expires IS NOT NULL AND cardinality(lineage_hashes)>0))
);
CREATE UNIQUE INDEX active_proof ON proof(pet_id,policy_id) WHERE status IN ('pending','verified');
CREATE TABLE block (
    owner_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    target_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,target_id), CHECK(owner_id<>target_id)
);
CREATE FUNCTION blocked(a uuid,b uuid) RETURNS boolean STABLE LANGUAGE sql AS $$
    SELECT EXISTS (SELECT 1 FROM block
                   WHERE (owner_id=a AND target_id=b) OR (owner_id=b AND target_id=a))
$$;
CREATE TABLE request_key (
    owner_id uuid NOT NULL REFERENCES account ON DELETE CASCADE,
    key uuid NOT NULL, action text NOT NULL, fingerprint text NOT NULL,
    result uuid NOT NULL DEFAULT gen_random_uuid(), created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY(owner_id,key)
);
