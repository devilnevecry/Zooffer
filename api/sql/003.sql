create table prechecks(
 id text primary key, update_id bigint unique not null, invoice uuid not null references invoices,
 allowed boolean not null, created timestamptz not null default now()
);
create table tickets(
 id uuid primary key default gen_random_uuid(),owner uuid not null references accounts on delete cascade,
 body text not null, created timestamptz not null default now()
);
