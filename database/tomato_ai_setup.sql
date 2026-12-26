create table public.admins(user_id uuid primary key references auth.users on delete cascade);
create table public.teams(id uuid primary key default gen_random_uuid(), name text not null,
 policy text not null default 'cheapest' check(policy in('cheapest','fastest','best')),
 rpm int not null default 60 check(rpm>0), budget_inr numeric not null default 100, used_inr numeric not null default 0,
 token_budget bigint not null default 1000000, used_tokens bigint not null default 0,
 blocked_topics text[] not null default '{}', created_at timestamptz not null default now());
create table public.memberships(user_id uuid references auth.users on delete cascade,
 team_id uuid references public.teams on delete cascade, primary key(user_id,team_id));
create table public.api_keys(id uuid primary key default gen_random_uuid(),
 team_id uuid not null references public.teams on delete cascade, key_hash text not null unique,
 revoked boolean not null default false, created_at timestamptz not null default now());
create table public.usage_ledger(id bigint generated always as identity primary key,
 team_id uuid not null references public.teams on delete cascade, request_id uuid not null unique,
 provider text, model text, input_tokens int, output_tokens int, cost_inr numeric, created_at timestamptz default now());
create table public.request_traces(request_id uuid primary key, team_id uuid not null references public.teams on delete cascade,
 provider text, model text, latency_ms int, status int, fallback boolean, created_at timestamptz default now());
create index on public.usage_ledger(team_id,created_at);
create index on public.request_traces(team_id,created_at);

create function public.reserve_budget(p_team uuid,p_tokens bigint,p_inr numeric) returns boolean
language plpgsql as $$ begin
 update public.teams set used_tokens=used_tokens+p_tokens, used_inr=used_inr+p_inr
 where id=p_team and used_tokens+p_tokens<=token_budget and used_inr+p_inr<=budget_inr;
 return found; end $$;
revoke execute on function public.reserve_budget from public,anon,authenticated;

create function public.can_see(t uuid) returns boolean language sql stable security definer set search_path='' as $$
 select exists(select 1 from public.admins where user_id=auth.uid())
 or exists(select 1 from public.memberships where user_id=auth.uid() and team_id=t) $$;

alter table public.admins enable row level security;
alter table public.teams enable row level security;
alter table public.memberships enable row level security;
alter table public.api_keys enable row level security;
alter table public.usage_ledger enable row level security;
alter table public.request_traces enable row level security;
revoke all on public.admins,public.teams,public.memberships,public.api_keys,public.usage_ledger,public.request_traces from anon,authenticated;
grant select on public.teams,public.memberships,public.usage_ledger,public.request_traces to authenticated;
grant select(id,team_id,revoked,created_at) on public.api_keys to authenticated;
create policy r on public.teams for select using(public.can_see(id));
create policy r on public.memberships for select using(public.can_see(team_id));
create policy r on public.api_keys for select using(public.can_see(team_id));
create policy r on public.usage_ledger for select using(public.can_see(team_id));
create policy r on public.request_traces for select using(public.can_see(team_id));
