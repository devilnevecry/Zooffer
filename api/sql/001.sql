create table accounts(
 id uuid primary key default gen_random_uuid(), login text unique, password text, telegram bigint unique,
 area text not null, consent text not null, alerts boolean not null default false,
 staff text check(staff in ('moderator','support')), otp bytea, last_step bigint,
 created timestamptz not null default now(), check(login is not null or telegram is not null)
);
create table sessions(
 digest text primary key, owner uuid not null references accounts on delete cascade,
 expires timestamptz not null, elevated timestamptz
);
create table used_auth(digest text primary key, created timestamptz not null default now());
create table audit(id uuid primary key default gen_random_uuid(), actor uuid references accounts on delete set null,
 action text not null, subject uuid, reason text not null, created timestamptz not null default now());
create table policies(
 revision text primary key, breed text not null, min_months int not null check(min_months>0),
 max_months int not null check(max_months>min_months), expert text not null, expires timestamptz not null,
 active boolean not null default false
);
create unique index one_policy on policies(breed) where active;
create table pets(
 id uuid primary key default gen_random_uuid(), owner uuid not null references accounts on delete cascade,
 name text not null, breed text not null, born date not null check(born<=current_date), sex text not null check(sex in ('f','m')),
 intact boolean not null, friendship boolean not null, breeding boolean not null, reviewed boolean not null default false,
 updated timestamptz not null default now()
);
create index pets_owner on pets(owner);
create table media(
 id uuid primary key default gen_random_uuid(),pet uuid not null references pets on delete cascade,
 kind text not null check(kind in ('photo','proof','vault')), encrypted bytea not null,
 state text not null default 'pending' check(state in ('pending','approved','rejected')),
 revision text references policies, lineage text[], expires timestamptz, created timestamptz not null default now(),
 unique(pet,kind)
);
create table votes(
 src uuid references pets on delete cascade,dst uuid references pets on delete cascade,
 goal text check(goal in ('friend','breed')), liked boolean not null, created timestamptz not null default now(),
 primary key(src,dst,goal), check(src<>dst)
);
create table matches(
 id uuid primary key default gen_random_uuid(), a uuid not null references pets on delete cascade,
 b uuid not null references pets on delete cascade,goal text not null check(goal in ('friend','breed')),
 created timestamptz not null default now(), closed timestamptz, check(a<b)
);
create unique index live_match on matches(a,b,goal) where closed is null;
create table messages(
 id uuid primary key default gen_random_uuid(), room uuid not null references matches on delete cascade,
 owner uuid not null references accounts on delete cascade, nonce uuid not null, body text not null,
 created timestamptz not null default now(), unique(owner,room,nonce)
);
create table blocks(owner uuid references accounts on delete cascade, target uuid references accounts on delete cascade,
 primary key(owner,target),check(owner<>target));
create function blocked(u uuid,v uuid) returns boolean stable language sql as $$
 select exists(select from blocks where (owner,target) in ((u,v),(v,u)))
$$;
create table entries(
 id uuid primary key default gen_random_uuid(),owner uuid not null references accounts on delete cascade,
 kind text not null check(kind in ('post','question','story','comment','group','walk','lost','service','shelter','catalog','hazard','place')),
 parent uuid references entries on delete cascade, body text not null, area text not null, breed text,
 state text not null default 'pending' check(state in ('pending','approved','closed','rejected')),
 starts timestamptz, capacity int check(capacity>0), expires timestamptz,
 photo uuid references media on delete set null,
 created timestamptz not null default now(), updated timestamptz not null default now()
);
create index timeline on entries(created desc,id desc);
create table interactions(
 id uuid primary key default gen_random_uuid(), entry uuid not null references entries on delete cascade,
 owner uuid not null references accounts on delete cascade,kind text not null check(kind in ('join','react','request','sighting','follow')),
 body text, state text not null default 'open' check(state in ('open','accepted','declined','done','cancelled')),
 created timestamptz not null default now(), unique(entry,owner,kind)
);
create table reports(id uuid primary key default gen_random_uuid(),owner uuid not null references accounts on delete cascade,
 subject uuid not null, reason text not null, resolved timestamptz, created timestamptz not null default now());
create table notices(id uuid primary key default gen_random_uuid(),owner uuid not null references accounts on delete cascade,
 subject uuid not null, kind text not null, created timestamptz not null default now(),seen boolean not null default false);
create table invoices(
 id uuid primary key default gen_random_uuid(),owner uuid references accounts on delete set null,
 payer bigint not null, amount int not null check(amount>0), currency text not null check(currency='XTR'),
 sku text not null,created timestamptz not null default now(), checked timestamptz, cancelled timestamptz
);
create table ledger(
 update_id bigint primary key, charge text not null, invoice uuid references invoices,
 kind text not null check(kind in ('paid','refund','unknown')), created timestamptz not null default now(),
 unique(charge,kind)
);
create unique index one_receipt on ledger(invoice) where kind='paid';
create view access_until as select owner,max(l.created+interval '30 days') as until from ledger l
join invoices i on l.invoice=i.id where l.kind='paid' and not exists
(select from ledger r where r.charge=l.charge and r.kind in ('refund','unknown')) group by owner;
