create table public.prompts(id uuid primary key default gen_random_uuid(), team_id uuid not null references public.teams on delete cascade,
 name text not null, active_version int not null default 1, unique(team_id,name));
create table public.prompt_versions(prompt_id uuid references public.prompts on delete cascade, version int, template text not null, primary key(prompt_id,version));
create table public.eval_datasets(id uuid primary key default gen_random_uuid(), team_id uuid not null references public.teams on delete cascade, name text not null);
create table public.eval_cases(id bigint generated always as identity primary key, dataset_id uuid not null references public.eval_datasets on delete cascade,
 variables jsonb not null, expected text not null);
create table public.eval_runs(id uuid primary key default gen_random_uuid(), team_id uuid not null references public.teams on delete cascade,
 dataset_id uuid not null references public.eval_datasets on delete cascade, prompt_id uuid not null references public.prompts on delete cascade,
 variants jsonb not null, status text not null default 'queued', created_at timestamptz default now());
create table public.eval_results(id bigint generated always as identity primary key, run_id uuid not null references public.eval_runs on delete cascade,
 case_id bigint not null references public.eval_cases on delete cascade, variant int not null, model text, correct boolean not null,
 latency_ms int, cost_inr numeric, error text);
do $$ declare t text; begin
 foreach t in array array['prompts','prompt_versions','eval_datasets','eval_cases','eval_runs','eval_results'] loop
  execute format('alter table public.%I enable row level security',t);
  execute format('revoke all on public.%I from anon,authenticated',t);
 end loop; end $$;
