-- Run once in the Supabase SQL editor.
create table if not exists public.backup_snapshot (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  schema_version int not null,
  payload text not null          -- encrypted on your laptop before upload
);

-- Row level security with no policies: only the secret (service) key can read or write.
alter table public.backup_snapshot enable row level security;
revoke all on public.backup_snapshot from anon, authenticated;
grant select, insert, delete on public.backup_snapshot to service_role;
