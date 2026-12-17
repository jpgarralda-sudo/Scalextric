-- 007: radius of an incident's estimated zone (call grouping, part C of incidents).
-- 0 = an exact point; NULL = not located. Only AI incidents get a radius above 0.

begin;

alter table incidents
    add column estimated_radius_m numeric check (estimated_radius_m >= 0);

update incidents set estimated_radius_m = 0 where estimated_zone is not null;

commit;
