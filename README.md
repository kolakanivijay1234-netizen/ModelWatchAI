# ModelWatch AI

**AI Model Reliability, Observability & Monitoring Platform**

- **Live Application (Vercel):** https://frontend-liard-one-78.vercel.app
- **Source Code (GitHub):** https://github.com/kolakanivijay1234-netizen/ModelWatchAI
- **Backend Deployment (Render Blueprint):** `render.yaml` (FastAPI + Managed PostgreSQL)

ModelWatch AI is a full-stack web application built with **React + TypeScript + Vite + Tailwind CSS** on the frontend and **FastAPI + SQLAlchemy + Pydantic** on the backend. It monitors AI model endpoints, tracks latency percentiles (avg, P50, P95, P99), error rates, token usage, configurable cost estimates, benchmark evaluations, drift/behaviour changes, explainable reliability scores, incidents, alerts, and tamper-evident hash-linked audit logs.

---

## Project Structure

```text
ModelWatchAI/
├── backend/
│   ├── app/
│   │   ├── api/v1/routes.py          # REST API endpoints
│   │   ├── core/                     # Config, JWT security, auth dependencies
│   │   ├── database/                 # SQLAlchemy engine, session, Base
│   │   ├── detection/                # Alert rules, incidents, version-change detection
│   │   ├── evaluation/               # Benchmark evaluation & drift engine
│   │   ├── models/models.py          # 16 relational database tables
│   │   ├── monitoring/               # Metrics & explainable reliability score
│   │   ├── schemas/schemas.py        # Pydantic request/response schemas
│   │   ├── services/                 # Audit log chaining, cost pricing, demo scenarios
│   │   ├── tests/test_api.py         # Pytest end-to-end API tests
│   │   └── main.py                   # FastAPI entrypoint
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── services/api.ts           # Axios client with Bearer token
│   │   ├── App.tsx                   # Complete dashboard (11 sections + demo runner)
│   │   ├── index.css
│   │   └── main.tsx
│   └── package.json
└── README.md
```

---

## Local Windows Setup (PowerShell)

### 1. Backend Setup

```powershell
cd C:\Users\chikk\.gemini\antigravity\scratch\ModelWatchAI\backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

- Swagger API Docs: http://127.0.0.1:8000/docs
- Health Check: http://127.0.0.1:8000/health

### 2. Frontend Setup

In a new PowerShell window (using `npm.cmd` if PowerShell blocks `npm.ps1`):

```powershell
cd C:\Users\chikk\.gemini\antigravity\scratch\ModelWatchAI\frontend
npm.cmd install
npm.cmd run dev
```

- Dashboard URL: http://localhost:5173

---

## Database: PostgreSQL & Local SQLite Fallback

The schema uses **16 relational SQLAlchemy tables** designed for PostgreSQL:
`users`, `organizations`, `organization_members`, `projects`, `model_endpoints`, `model_requests`, `evaluation_datasets`, `evaluation_cases`, `evaluation_runs`, `evaluation_results`, `model_baselines`, `incidents`, `alert_rules`, `alerts`, `audit_events`, `provider_pricing`.

- **Default local dev**: Uses `sqlite:///./modelwatch.db` so you can run and test immediately even if PostgreSQL is not installed locally.
- **PostgreSQL**: Set `DATABASE_URL=postgresql://postgres:your_password@localhost:5432/modelwatch` in `backend/.env`.

---

## Running Tests

```powershell
cd C:\Users\chikk\.gemini\antigravity\scratch\ModelWatchAI\backend
python -m pytest app/tests/test_api.py -v
```

The automated test suite verifies:
- User registration, login, and JWT authentication (`/auth/me`)
- Organization-level data isolation
- Project & model endpoint registration
- Request ingestion & real DB metrics calculation
- All 6 synthetic demonstration scenarios (`normal`, `slow_latency`, `api_failures`, `quality_degradation`, `version_change`, `cost_spike`)
- Incident generation
- Tamper-evident audit log verification **and** detection of a modified record

---

## Security & Limitations

- **Password hashing**: `bcrypt` via Python `bcrypt`.
- **Auth**: JWT Bearer tokens; secrets loaded from environment variables.
- **No plaintext API keys**: ModelWatch AI does not store provider API keys in the dashboard.
- **Audit Log Limitation**: Hash chaining (SHA-256) detects modifications to recorded history, but cannot prevent a privileged database operator from rewriting the entire chain. Stronger protection requires externally anchored or signed checkpoints.
- **Reliability Score**: The 0–100 score is a transparent, configurable weighted heuristic (`0.30 Availability + 0.25 Latency + 0.25 Error Rate + 0.20 Evaluation Quality`), not an industry-certified standard.
- **Drift Detection**: Only reports exposed `reported_model_version` changes and measurable changes in observed metrics/benchmarks. It does not claim to discover hidden provider model changes.
- **Synthetic Data**: All demonstration scenarios are explicitly labelled as synthetic demo data.
