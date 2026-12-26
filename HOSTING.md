# Host it: Netlify (dashboards) + Render (Python) + Supabase (database)
The semantic cache is off in this version. Free tiers can change.

1. **Supabase:** follow `database/README.md`.
2. **GitHub:** push this folder to a private repository. Do not add a `.env` file.
3. **Render > New > Key Value:** free plan. Copy its Internal URL.
4. **Render > New > Web Service:** choose the repository, language Docker, free plan, same region as step 3. Add environment variables:
   `DATABASE_URL` (Supabase session pooler), `REDIS_URL` (step 3), `KEY_HASH_SECRET` (32+ random characters), `ADMIN_TOKEN` (another one),
   `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `GEMINI_MODELS`, `GROQ_MODELS`, `ENABLE_EVAL_ENDPOINTS=false`.
5. **Edit two files:** put your Render address in `netlify/_redirects`; put your Supabase URL and anon key (never the service-role key) in `netlify/config.js`.
6. **Netlify:** open https://app.netlify.com/drop and drag in the `netlify` folder.
7. Sign in at `https://<your-site>.netlify.app/#admin` (make yourself administrator first, see `database/README.md`).

A free Render service sleeps when idle and takes about a minute to wake. If a page fails to load, wait and press Retry. Set `ENABLE_EVAL_ENDPOINTS=true` only while evaluators need it.
