create table public.audit_logs(id bigint generated always as identity primary key, user_id uuid not null,
 action text not null, team_id uuid, created_at timestamptz not null default now());
alter table public.audit_logs enable row level security;
revoke all on public.audit_logs from anon,authenticated;
