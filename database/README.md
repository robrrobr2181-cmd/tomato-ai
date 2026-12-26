# Database setup (Supabase)
1. Create a new project at supabase.com and save the database password.
2. In SQL Editor, run these once each, in order: `tomato_ai_setup.sql`, then `migrations/002` to `005`. Use a fresh project; the scripts are not re-runnable.
3. Verify (expect 16 tables, all with `rowsecurity` true):

       select tablename,rowsecurity from pg_tables where schemaname='public' order by 1;

4. Authentication: enable the Email provider, turn off public sign-ups, and add users under Authentication > Users.
5. First administrator (SQL Editor):

       insert into admins select id from auth.users where email='you@example.com';

6. Connection settings for `.env`:
   - `DATABASE_URL`: Connect > Session pooler. URL-encode special characters in the password.
   - `SUPABASE_URL` and `SUPABASE_ANON_KEY`: Project Settings > API (anon or publishable key only).

The backend connects as the database owner, which bypasses row-level security, so it enforces team access itself. Keep `DATABASE_URL` secret.
