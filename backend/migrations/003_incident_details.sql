-- What kind of incident it is, where, and a short description.
-- Run once, after 002_users_and_gazetteer.sql.

begin;

alter table incidents
    add column event_type   text check (event_type in ('fire', 'road_closure')),
    add column municipality text references municipalities (name),
    add column description  text;

commit;
