create extension if not exists vector with schema extensions;
create table public.semantic_cache(id bigint generated always as identity primary key,
 team_id uuid not null references public.teams on delete cascade, context_hash text not null,
 embedding extensions.vector(384) not null, response jsonb not null, expires_at timestamptz not null);
create index on public.semantic_cache(team_id,context_hash,expires_at);
alter table public.semantic_cache enable row level security;
revoke all on public.semantic_cache from anon,authenticated;
alter table public.request_traces add column cache_hit boolean not null default false;
