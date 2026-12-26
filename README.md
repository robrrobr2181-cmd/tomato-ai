# 🍅 Tomato AI

**One Gateway. Every AI. Total Control.**

Tomato AI is an LLM gateway: product teams call one API, and it routes each request to Google Gemini or Groq with budgets, rate limits, privacy checks and usage tracking.

## 🔗 Live demo
**https://peaceful-muffin-acdfa8.netlify.app**

| Page | Link |
|---|---|
| Home | https://peaceful-muffin-acdfa8.netlify.app |
| Team Dashboard | https://peaceful-muffin-acdfa8.netlify.app/#team |
| Admin Dashboard | https://peaceful-muffin-acdfa8.netlify.app/#admin |
| API docs | https://tomato-ai-backend-xzat.onrender.com/docs |

**Demo login**
- Email: robrrobr1315@gmail.com
- Password: roshanbr@1315

> The free backend sleeps when idle. The first request can take about a minute.

## ❓ Why it is used
When every team connects to AI providers directly, API keys get scattered, spending is hard to track and personal data can leak. Tomato AI puts one controlled gateway in the middle.

## 🔄 How it works

```mermaid
flowchart TD
    U[User or team app] --> N[Netlify dashboards]
    U --> A
    N --> A[FastAPI gateway on Render]
    A --> K{Valid team key?}
    K -- No --> E1[401 error]
    K -- Yes --> L{Within rate limit?}
    L -- No --> E2[429 error]
    L -- Yes --> G[Mask personal data and check blocked topics]
    G -- Blocked --> E3[400 error]
    G --> B{Budget available?}
    B -- No --> E4[429 error]
    B -- Yes --> R[Choose provider by team policy]
    R --> P1[Groq]
    R --> P2[Gemini]
    P1 -. on failure .-> P2
    P2 -. on failure .-> P1
    P1 --> S[Reply to user]
    P2 --> S
    S --> Q[Record usage and queue trace]
    Q --> W[Background worker]
    W --> D[(Supabase PostgreSQL)]
    Q --> D
```

## ✨ Features
- OpenAI-style chat API with streaming and tool calling
- Routing policies, retries, automatic fallback and circuit breaker
- Team budgets, token limits and requests-per-minute limits
- Masking of email, phone, Aadhaar, PAN and some Hindi personal data
- Blocked topics and JSON Schema validation with one repair attempt
- Prompt versions and evaluations
- Refund-resolution agent with mock orders
- Request traces, analytics and audit log
- A/B routing, shadow traffic and an MCP server

## 🧰 Technology
| Part | Technology | Hosted on |
|---|---|---|
| Dashboards | HTML, CSS, JavaScript | Netlify |
| Backend and worker | Python, FastAPI | Render |
| Database and login | Supabase (PostgreSQL) | Supabase |
| Queue and rate limits | Redis-compatible Key Value | Render |
| AI models | `gemini-3.1-flash-lite`, `openai/gpt-oss-20b` | Google, Groq |

## 📁 Project structure
```
tomato-ai/
├── backend/            Python API and worker
│   ├── main.py         Gateway, routing, budgets, endpoints
│   ├── guard.py        Personal data masking
│   ├── checks.py       Cache rules, JSON Schema, prompt variables
│   ├── cache.py        Semantic cache (off in this deployment)
│   ├── registry.py     Prompts and evaluation datasets
│   ├── evals.py        Runs evaluations
│   ├── agent.py        Refund agent
│   ├── analytics.py    Usage reports
│   ├── portal.py       Team Dashboard API
│   ├── admin.py        Admin Dashboard API
│   └── worker.py       Background jobs
├── netlify/            Website and dashboards
├── database/           SQL setup, migrations, demo data
├── mcp_server/         Use Tomato AI from MCP clients
├── tests/              Automated tests
├── scripts/            Load test
├── Dockerfile          Backend build for Render
├── HOSTING.md          Deployment steps
└── API_DOCUMENTATION.md
```

See [Architecture](ARCHITECTURE.md) for the system design.

## 🚀 How to use
**Admin**
1. Sign in on the Admin page.
2. Create a team, for example `Demo Support`, 5 requests per minute, budget 100, blocked topic `casino`.
3. Add a member by their login email.

**Team**
1. Sign in on the Team page and click **Create key**.
2. Copy the `tom_...` key (shown once).
3. Paste it into the Playground, type a prompt and click **Send**.

**From your own code**
```bash
curl https://tomato-ai-backend-xzat.onrender.com/v1/chat/completions \
  -H "Authorization: Bearer YOUR_TEAM_KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Hello"}]}'
```

## 🧪 Test cases
| Prompt | Expected result |
|---|---|
| `Explain an API gateway in two sentences.` | Answer with token usage |
| `Repeat this: my email is test@example.com` | Email replaced by `[EMAIL]` |
| `Give me casino tips` | `Blocked topic` error |
| `Hi` six times in one minute (limit 5) | `Rate limit exceeded` |

## 💡 Ways to use it
- A shared AI API for several product teams
- A customer support or refund assistant
- Comparing prompts and models before release
- Controlling AI spending and protecting personal data
- Connecting AI tools through the MCP server

## 🗄️ Setup
Run `database/tomato_ai_setup.sql`, then the files in `database/migrations` in order. Then follow `HOSTING.md`. Keep all secrets in environment variables.

## ⚠️ Current limitations
- Semantic cache is off in the hosted version.
- Providers and models are changed through environment variables.
- The 50 ms gateway overhead target is not met under high load.
- This is a student/demo build on free tiers, not production ready.
