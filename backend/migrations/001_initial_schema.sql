-- Initial schema for the Scalextric emergency center (SIMULATION).
-- Geography is real; calls, incidents, resources and people are fictitious.
-- Run once on an empty database.

begin;

create schema if not exists extensions;
create extension if not exists postgis with schema extensions;

-- Reference geography -------------------------------------------------------

create table municipalities (
    ine_code     text primary key,
    name         text not null unique,
    location     extensions.geography(Point, 4326) not null,
    source       text not null,
    retrieved_at date,
    notes        text
);

create table gazetteer (
    id           bigint generated always as identity primary key,
    ine_code     text unique,                -- empty for places without an INE code
    name         text not null,
    municipality text references municipalities (name),
    type         text not null,              -- municipality, locality, ...
    location     extensions.geography(Point, 4326) not null,
    source       text not null,
    retrieved_at date,
    notes        text
);

create table bases (
    id                bigint generated always as identity primary key,
    name              text not null unique,
    municipality_code text references municipalities (ine_code),
    location          extensions.geography(Point, 4326) not null
);

-- Inventory -----------------------------------------------------------------

create table vehicles (
    id               bigint generated always as identity primary key,
    call_sign        text not null unique,
    type             text not null,
    min_crew         integer not null check (min_crew >= 1),
    water_capacity_l integer not null default 0 check (water_capacity_l >= 0),
    fuel_percent     integer not null default 100 check (fuel_percent between 0 and 100),
    base_id          bigint references bases (id),
    status           text not null default 'available'
                     check (status in ('available', 'en_route', 'on_scene', 'returning', 'out_of_service'))
);

create table personnel (
    id            bigint generated always as identity primary key,
    call_sign     text not null unique,      -- never a real name
    role          text not null,
    shift         text not null,
    base_id       bigint references bases (id),
    vehicle_id    bigint references vehicles (id),
    on_duty_since timestamptz,               -- hours on duty are computed from this
    status        text not null default 'available'
                  check (status in ('available', 'en_route', 'on_scene', 'returning', 'out_of_service'))
);

create table equipment (
    id                 bigint generated always as identity primary key,
    type               text not null,
    total_quantity     integer not null check (total_quantity >= 0),
    available_quantity integer not null check (available_quantity >= 0),
    min_recommended    integer not null default 0 check (min_recommended >= 0),
    location           text not null,
    check_due_date     date,                 -- expiry or next inspection
    check (available_quantity <= total_quantity)
);

create table maintenance_records (
    id              bigint generated always as identity primary key,
    vehicle_id      bigint not null references vehicles (id),
    kind            text not null check (kind in ('preventive', 'breakdown')),
    opened_at       timestamptz not null default now(),
    closed_at       timestamptz,             -- empty while the record is open
    next_check_date date,
    itv_expiry_date date,
    notes           text,
    check (closed_at is null or closed_at >= opened_at)
);

-- Map -----------------------------------------------------------------------

create table incidents (
    id                  bigint generated always as identity primary key,
    estimated_zone      extensions.geography(Geometry, 4326),  -- empty if not located yet
    verification_status text not null default 'unverified'
                        check (verification_status in ('unverified', 'confirmed', 'dismissed')),
    verification_source text,
    verified_by         text,
    verified_at         timestamptz,
    priority_score      numeric,
    priority_factors    jsonb,
    manual_rank         integer,             -- operator override; reason goes to audit_log
    created_at          timestamptz not null default now(),
    check (verification_status <> 'confirmed'
           or (coalesce(trim(verification_source), '') <> '' and verified_by is not null))
);

create table calls (
    id               bigint generated always as identity primary key,
    code             text unique,            -- C01..C20 in the simulation script
    received_at      timestamptz not null default now(),
    text             text not null,
    caller_location  extensions.geography(Point, 4326),
    observed_bearing numeric check (observed_bearing >= 0 and observed_bearing < 360),
    extraction       jsonb,                  -- validated output from Claude
    incident_id      bigint references incidents (id),
    grouping_reason  text
);

create table road_closures (
    id                  bigint generated always as identity primary key,
    description         text not null,
    segment             extensions.geography(LineString, 4326),
    call_id             bigint references calls (id),
    verification_status text not null default 'unverified'
                        check (verification_status in ('unverified', 'confirmed', 'dismissed')),
    verification_source text,
    verified_by         text,
    verified_at         timestamptz,
    created_at          timestamptz not null default now(),
    check (verification_status <> 'confirmed'
           or (coalesce(trim(verification_source), '') <> '' and verified_by is not null))
);

create table assignments (
    id           bigint generated always as identity primary key,
    incident_id  bigint not null references incidents (id),
    vehicle_id   bigint references vehicles (id),
    personnel_id bigint references personnel (id),
    assigned_by  text not null,
    assigned_at  timestamptz not null default now(),
    released_at  timestamptz,
    check (num_nonnulls(vehicle_id, personnel_id) = 1)
);

-- A resource can have only one active assignment.
create unique index one_active_assignment_per_vehicle
    on assignments (vehicle_id) where released_at is null;
create unique index one_active_assignment_per_person
    on assignments (personnel_id) where released_at is null;

create table public_alerts (
    id                bigint generated always as identity primary key,
    incident_id       bigint not null references incidents (id),
    municipality_code text not null references municipalities (ine_code),
    body              text not null,
    created_at        timestamptz not null default now(),
    approved_by       text,
    approved_at       timestamptz,
    published_at      timestamptz,
    -- Nothing is published without a person's approval.
    check (published_at is null or (approved_by is not null and approved_at is not null))
);

create table audit_log (
    id          bigint generated always as identity primary key,
    occurred_at timestamptz not null default now(),
    actor       text not null,
    action      text not null,
    entity_type text not null,
    entity_id   bigint,
    reason      text,
    details     jsonb
);

-- Supabase publishes the public schema through its web API. Enabling row level
-- security with no policies blocks that route; the backend connects directly.
alter table municipalities      enable row level security;
alter table gazetteer           enable row level security;
alter table bases               enable row level security;
alter table vehicles            enable row level security;
alter table personnel           enable row level security;
alter table equipment           enable row level security;
alter table maintenance_records enable row level security;
alter table incidents           enable row level security;
alter table calls               enable row level security;
alter table road_closures       enable row level security;
alter table assignments         enable row level security;
alter table public_alerts       enable row level security;
alter table audit_log           enable row level security;

commit;
