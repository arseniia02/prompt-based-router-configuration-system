# Prompt-Based Network Intelligence Application

The application helps Network Engineers configure VyOS routers using natural-language requests. Its aim is to automate command preparation while keeping each change subject to validation, risk assessment and explicit authorization. Engineers can also inspect the current router state without changing the configuration.

## Getting started

- [Developer Guide](DEVELOPER_GUIDE.md) covers local installation, the VyOS virtual machine, PostgreSQL setup and startup commands.
- [User Guide](USER_GUIDE.md) covers initial registration, both user roles, example prompts, approval and troubleshooting.

For local development, open the [web application](http://127.0.0.1:5173/) after starting both services. The [health endpoint](http://127.0.0.1:8000/api/health) checks whether the backend responds. Use **Test Connection** on the saved router to check SSH access separately.

## How a change reaches the router

1. The **Administrator** registers the router, tests connectivity, creates engineer accounts and assigns privilege levels.
2. The **Network Engineer** selects a router and configuration domain in Chat Workspace. Connectivity covers routing, NAT and DNS. Network Segmentation covers VLANs and network segments. Access Control covers firewall rules and management access.
3. The AI model interprets the request. The backend matches the operation to an active policy in the selected domain and uses its stored VyOS template to prepare commands. The engineer reviews the preview, router-state checks and risk assessment.
4. The engineer confirms their password. Changes above their privilege level require Administrator approval. Failed validation and critical risk block deployment.
5. After approval, the engineer can reopen the saved request in **My Requests**. Only **Send Configuration** starts deployment over SSH. The backend collects the resulting router state and checks whether the requested change took effect. If verification is inconclusive, inspect the router before retrying.

## Project structure

| Location | Responsibility |
| --- | --- |
| [frontend/src](frontend/src/) | React pages, reusable components and API requests. The [Vite proxy](frontend/vite.config.js) forwards local `/api` requests to FastAPI. |
| [backend/app/api](backend/app/api/) | FastAPI endpoints, session checks and role restrictions. |
| [backend/app/services](backend/app/services/) | AI integration, policy selection, template processing, approvals, deployment and audit logging. [Policy checks](backend/app/services/checks/) validate router state before and after changes. |
| [backend/app/utils](backend/app/utils/) | SSH communication, credential resolution and security utilities. |
| [databases](databases/README.md) | PostgreSQL schema, seed data, table relationships and migration order. |
| [backend/tests](backend/tests/) | Isolated checks and privilege workflow tests. |

## Local configuration

The [backend settings](backend/app/config.py) read `DATABASE_URL` and `AI_PROVIDER`. Configure `OPENAI_API_KEY` and `OPENAI_MODEL` for OpenAI, or `LOCAL_AI_BASE_URL` and `LOCAL_AI_MODEL` for a local model. Keep passwords and API keys out of version control. The router record stores a credential reference.

The interface name and management address in the Developer Guide are lab examples. Check the VM adapter mapping before applying them.
