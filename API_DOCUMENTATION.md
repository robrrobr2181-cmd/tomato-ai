# API
Interactive schema: `/docs` on the API. Some request bodies are only described here.

## Gateway (`Authorization: Bearer <team key>`)
- `POST /v1/chat/completions`: `messages`, `model` (ID or `auto`), `stream`, `tools`, `tool_choice`, `temperature`, `top_p`, `stop`, `max_tokens` (capped at 4096), `response_format`, `prompt` `{name,variables,version?}`. Other fields are ignored.
  - Header `X-Tomato-Chaos: fail-provider=gemini|groq`.
  - Errors: 400 invalid or blocked, 401 bad key, 429 rate or budget, 502 providers or schema failed.
- `GET /v1/cache/stats`, `DELETE /v1/cache`
- `POST /v1/prompts` `{name,template}`; `GET /v1/prompts/{name}`; `POST /v1/prompts/{name}/activate/{version}`
- `POST /v1/evals/datasets` `{name,cases:[{variables,expected}]}`
- `POST /v1/evals/runs` `{dataset_id,prompt,variants:[{version,model}]}`; `GET /v1/evals/runs/{id}`
- `POST /v1/agents/refund` `{message}`
- `GET /v1/analytics?days=7`

## Evaluation
- `POST /api/eval/team` optional `{rpm,budget_inr,blocked_topics}` returns `{api_key}`
- `GET /api/eval/providers` returns `{providers}`

When `ENABLE_EVAL_ENDPOINTS` is not `true`, both need `x-admin-token`.

## Operator
- `GET /api/admin/analytics` (`x-admin-token`, 32+ characters)

## Dashboards (Supabase access token as Bearer)
- Team: `GET /api/me`, `POST /api/me/keys`, `DELETE /api/me/keys/{id}`
- Admin: `GET /api/admin/console`, `POST /api/admin/console/teams`, `PUT .../teams/{id}`, `POST .../teams/{id}/keys`, `POST .../teams/{id}/members` `{email}`
