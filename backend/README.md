# Router Automation Backend

FastAPI backend for the Prompt-Based Network Intelligence Application for Automation of Network Router Configuration.

## Purpose

This backend connects the frontend to the PostgreSQL database schema in `databases/` and provides the service flow for:

- authentication and initial administrator setup;
- administrator user management;
- router SSH connection metadata and connection testing;
- audit log listing;
- prompt-based configuration generation;
- deployment authorization;
- post-deployment state collection and verification metadata checks.

The backend does not create fake users, routers, audit records, generated commands, or router state. Data is read from PostgreSQL or collected from real backend integrations.

## Setup

1. Create and migrate the PostgreSQL database using the SQL files in `../databases`.
2. Create a virtual environment.
3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Copy `.env.example` to `.env` and set values:

```env
DATABASE_URL=postgresql+psycopg2://postgres:password@localhost:5432/router_automation_db
AI_PROVIDER=openai
OPENAI_API_KEY=
OPENAI_MODEL=
LOCAL_AI_BASE_URL=http://localhost:11434
LOCAL_AI_MODEL=gemma
JWT_SECRET_KEY=change_this
JWT_ALGORITHM=HS256
VYOS_ROUTER_01_PASSWORD=
```

5. Run:

```bash
uvicorn app.main:app --reload
```

## Security Notes

Router passwords/private keys are not stored in SQL. `router_connections.credential_reference` stores the environment variable name or secret-manager key. For example, a router row can reference `VYOS_ROUTER_01_PASSWORD`, and the real value is read from `.env` or the process environment when SSH is attempted.

Configuration templates start after SSH login is already established. SSH login credentials do not belong in configuration templates.

## API Surface

- `GET /api/auth/initial-admin-exists`
- `POST /api/auth/login`
- `POST /api/auth/initial-admin`
- `GET /api/users`
- `POST /api/users`
- `PATCH /api/users/{user_id}/status`
- `POST /api/users/{user_id}/reset-password`
- `GET /api/routers`
- `POST /api/routers`
- `PUT /api/routers/{router_id}`
- `POST /api/routers/{router_id}/test-connection`
- `GET /api/routers/active`
- `GET /api/routers/available`
- `POST /api/routers/{router_id}/collect-baseline`
- `GET /api/audit-logs`
- `POST /api/configuration/generate`
- `POST /api/configuration/authorize-deployment`
- `GET /api/ai/providers`

## Configuration Flow

`process_configuration_request()` performs the backend orchestration:

1. Extract intent through OpenAI or local Gemma/Ollama-compatible API.
2. Match the extracted domain and intent type to `network_policies`.
3. Load the recommended `configuration_templates` row.
4. Test/collect pre-generation router state with policy command codes.
5. Render template commands from extracted parameters.
6. Run deterministic validation and risk checks.
7. Return generated commands for review only.

Deployment is not performed during generation. `authorize-deployment` must be called after the frontend authorization modal.

## Handler Registry

Reusable check handlers live under `app/services/checks/`. `handler_registry.py` maps database `conflict_check_type` and `verification_logic_type` names to Python functions. JSONB command-code arrays remain in the database design and are not replaced by extra junction tables.

