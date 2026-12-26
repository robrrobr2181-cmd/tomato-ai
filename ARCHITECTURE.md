# Tomato AI: Architecture

## 1. System overview

```mermaid
flowchart LR
    U[Browser] --> N[Netlify<br/>HTML, CSS, JS]
    U -- sign in --> SA[Supabase Auth]
    N -- "/api and /v1 proxy" --> API
    C[Team apps and MCP clients] --> API
    subgraph Render
      API[FastAPI gateway]
      W[Worker, same container]
      R[(Key Value / Redis)]
    end
    API --> DB[(Supabase PostgreSQL)]
    API --> R
    R --> W
    W --> DB
    W -- evaluations --> API
    API --> G[Gemini]
    API --> Q[Groq]
```

## 2. Components

| Component | Files | Job |
|---|---|---|
| Dashboards | `netlify/` | Home, Team and Admin pages |
| Gateway | `backend/main.py` | Authentication, limits, routing, streaming |
| Guardrails | `guard.py`, `checks.py` | Masking, JSON Schema, cache rules |
| Cache | `cache.py` | Per-team semantic cache (off when hosted) |
| Prompts and evaluations | `registry.py`, `evals.py` | Versions, datasets, comparisons |
| Refund agent | `agent.py` | Tool loop over mock orders |
| Dashboard APIs | `portal.py`, `admin.py`, `analytics.py` | Data and management |
| Worker | `worker.py` | Saves traces and runs evaluations |

## 3. Request flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as Gateway
    participant R as Redis
    participant D as Database
    participant P as Provider
    C->>A: POST /v1/chat/completions
    A->>D: Check API key hash
    A->>R: Count requests per minute
    A->>A: Mask personal data, check blocked topics
    A->>D: Reserve budget
    A->>P: Send request (retry or fall back)
    P-->>A: Reply
    A->>D: Settle actual usage
    A--)R: Queue trace
    A-->>C: Response
    Note over R,D: The worker later saves the trace
```

For streaming requests, usage is settled after the stream ends.

## 4. Reliability
- **Routing:** each team uses the `cheapest`, `fastest` or `best` policy. Cheapest and best follow a configured provider order; fastest sorts by recent response time.
- **Retry:** network errors, 429 and 5xx responses get a second attempt with a random delay.
- **Fallback:** the next approved provider is tried, only before any reply bytes are sent.
- **Circuit breaker:** three consecutive failed requests pause a provider for 30 seconds. This state is held per API process.
- **Chaos testing:** `X-Tomato-Chaos: fail-provider=groq` or `gemini`.

## 5. Security
- Team API keys are stored only as HMAC-SHA256 hashes.
- Dashboard logins are verified with Supabase Auth, and admin rights come from the `admins` table.
- Row Level Security limits direct database access. The backend connects as the database owner, so it enforces team separation itself.
- Secrets stay in Render environment variables. Only the Supabase anon key is in the website.
- Masking is pattern-based and can miss personal data.

## 6. Data model

| Area | Tables |
|---|---|
| Access | `admins`, `teams`, `memberships`, `api_keys` |
| Usage | `usage_ledger`, `request_traces` |
| Cache | `semantic_cache` |
| Prompts and evaluations | `prompts`, `prompt_versions`, `eval_datasets`, `eval_cases`, `eval_runs`, `eval_results` |
| Refunds | `refund_orders`, `refund_cases` |
| Audit | `audit_logs` |

## 7. Limitations
- A single free instance that sleeps when idle.
- The free Key Value store keeps queued jobs in memory only.
- The semantic cache is off in the hosted version.
- The 50 ms overhead target is not met under high load.
