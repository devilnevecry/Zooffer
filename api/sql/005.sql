alter table interactions add column slot timestamptz;
create unique index one_confirmed_booking on interactions(entry,slot)
where kind='request' and slot is not null and state in ('accepted','done');
alter table blocks add column id uuid not null default gen_random_uuid() unique,
 add column created timestamptz not null default now();
