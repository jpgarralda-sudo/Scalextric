-- Retiring a resource keeps it (and its history) but takes it out of use.
-- Empty retired_at means in use. Run once, after 004_sessions.sql.

begin;

alter table bases     add column retired_at timestamptz;
alter table vehicles  add column retired_at timestamptz;
alter table personnel add column retired_at timestamptz;
alter table equipment add column retired_at timestamptz;

commit;
