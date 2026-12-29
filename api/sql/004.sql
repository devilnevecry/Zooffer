alter table pets add column rejected boolean not null default false;
create index entries_parent on entries(parent);
create index interaction_owner on interactions(owner);
create index notices_owner on notices(owner,created desc);
create index messages_room on messages(room,created desc);
