-- Incident types (fixed list plus 'other' with free text), who created it and how, and closing.
-- incidents is empty when this runs. Run once, after 005_retired.sql.

begin;

alter table incidents drop constraint incidents_event_type_check;

alter table incidents
    alter column event_type set not null,
    add constraint incidents_event_type_check check (event_type in (
        'generic', 'fire', 'collapse', 'traffic_accident', 'flood', 'rescue', 'road_closure', 'other')),
    -- free text only for 'other', and then required
    add column custom_type text check (char_length(custom_type) <= 60),
    add constraint incidents_other_needs_custom_type
        check ((event_type = 'other') = (coalesce(trim(custom_type), '') <> '')),
    add column origin text not null default 'manual' check (origin in ('manual', 'ai')),
    add column created_by text,
    -- empty while open; all three set when closed
    add column closed_at timestamptz,
    add column closed_by text,
    add column closure_reason text,
    add constraint incidents_closed_check check (num_nulls(closed_at, closed_by, closure_reason) in (0, 3));

commit;
