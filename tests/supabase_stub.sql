-- Minimal stand-in for Supabase objects. For throwaway test databases only.
create schema auth; create table auth.users(id uuid primary key,email text);
create function auth.uid() returns uuid language sql as 'select null::uuid';
create schema extensions;
do $$ begin
 if not exists(select 1 from pg_roles where rolname='anon') then create role anon; end if;
 if not exists(select 1 from pg_roles where rolname='authenticated') then create role authenticated; end if; end $$;
