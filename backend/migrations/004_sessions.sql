-- Login sessions. The cookie holds a random token; only its SHA-256 is stored.
-- Run once, after 003_incident_details.sql.

begin;

create table sessions (
    token_hash text primary key,
    user_id    bigint not null references users (id) on delete cascade,
    created_at timestamptz not null default now(),
    expires_at timestamptz not null
);

-- Same protection as the other tables: no access through the Supabase web API.
alter table sessions enable row level security;

commit;
