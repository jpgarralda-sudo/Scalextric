-- Web users (the page controllers) and two missing gazetteer columns.
-- Run once, after 001_initial_schema.sql.

begin;

create table users (
    id            bigint generated always as identity primary key,
    username      text not null unique,          -- fictitious call sign, never a real name
    password_hash text not null,                 -- never the plain password
    first_name    text not null,                 -- fictitious, never a real person
    last_name     text not null,                 -- fictitious, never a real person
    email         text not null unique           -- reserved domains only, so it cannot be real
                  check (email ~* '^[^@[:space:]]+@([a-z0-9-]+\.)*(example\.(com|org|net)|example|test)$'),
    is_admin      boolean not null default false,
    active        boolean not null default true,
    created_at    timestamptz not null default now()
);

-- Same protection as the other tables: no access through the Supabase web API.
alter table users enable row level security;

alter table gazetteer
    add column aliases text,                     -- popular names, separated by "|"
    add column ngbe_id text unique;              -- identifier in the official IGN gazetteer

commit;
