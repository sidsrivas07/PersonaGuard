# PersonaGuard

PersonaGuard is a local, consent-first digital footprint demo. A FastAPI backend stores each account's data in a separate SQLite file, a React/Vite frontend shows findings and remediation steps, and optional local InsightFace code detects and compares consented portraits. The default mode is cached and works without API keys. `LLM_ENABLED=false` by default; raw photos are never sent to an LLM.

The cached demo baseline is **68 exposure score / 27 findings / 4 critical / 6 sources**. Newly discovered `needs_confirmation` results are excluded from the score until the user confirms them. The demo outbox stores drafts locally and sends no email.

## Setup

Use Python 3.10+ and Node.js 18+. From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Copy the printed random value into `JWT_SECRET=` in `.env`. Keep `.env` local. Then create the three fake demo accounts:

```bash
python -m backend.seed_team --reset
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```bash
cd Frontend
npm install
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The frontend proxies `/api` to the backend. Registration, login, and `/api/health` are public; all other routes require a bearer token. Registration creates a separate local data database. Passwords are bcrypt hashed; JWTs expire after 30 minutes and are stored in browser session storage. Logout clears the token and in-memory page data. This is a local demo, not a deployment guide.

## Demo accounts

These are **fake, demo-only** credentials. The common password is `PersonaGuard-Demo-2026!`.

| Account | Email |
| --- | --- |
| Demo Member One | `member1@example.invalid` |
| Demo Member Two | `member2@example.invalid` |
| Demo Member Three | `member3@example.invalid` |

`python -m backend.seed_team --reset --member 1` resets only member one. `python -m backend.seed_team --reset --sandbox` loads five fake personas with empty finding lists for sandbox scans. The added sandbox accounts are `zero@example.invalid` and `collision@example.invalid`, with the same demo password. After sandbox seeding, run `python -m backend.seed_team --reset` to restore the three cached baselines.

## Modes and configuration

Set `DEMO_MODE` in `.env` before starting the backend, or choose the mode in Settings for the current backend process:

| Mode | Behavior |
| --- | --- |
| `cached` | Six labeled cached sources; no external calls. |
| `sandbox` | Local fake web at `SANDBOX_BASE_URL`; source failures shown. |
| `live` | Configured real connectors only; unavailable sources skipped. |
| `hybrid` | Real connectors where configured, cached fallback with a reason. |

`SANDBOX_BASE_URL` is restricted in code to `http://localhost:9000` or `http://127.0.0.1:9000`. It cannot be supplied by an API caller. See [sandbox/README.md](sandbox/README.md) for the fake sites and ground truth.

| Variable | Purpose |
| --- | --- |
| `JWT_SECRET` | Required signing secret, at least 32 characters. Never commit it. |
| `PERSONAGUARD_DB_PATH` | Optional account registry SQLite path; each account gets an adjacent `_user_ID.db` file. |
| `BRAVE_SEARCH_API_KEY` or `SERPAPI_API_KEY` | Name search, selected by `NAME_SEARCH_PROVIDER`. |
| `HIBP_API_KEY` | Breach lookup. |
| `GITHUB_PAT` | GitHub connector for the user's own account. |
| `LLM_ENABLED` | Optional text classifier refinement; leave `false` for offline use. |
| `SCAN_RATE_LIMIT_PER_HOUR` | Per-account scan limit. |
| `CONNECTOR_TIMEOUT`, `CONNECTOR_RETRY_DELAY` | Connector timeouts and retry delay. |

Missing keys show `unconfigured` in connector health. Failed sources show `failing` after a scan. No API key is needed for cached or sandbox mode.

## Six-minute demo script

1. **0:00–0:45** Sign in with demo member one. Show the profile and local account boundary.
2. **0:45–1:20** Review scan consent in My Identity. Give consent for the fake profile. For a local face demonstration, the supplied portrait is at `sandbox/gallery/reference.jpg` and candidate photos are in the sandbox gallery; upload it manually and review results as unconfirmed candidates. Keep the images local.
3. **1:20–2:20** Start `python -m sandbox.server` in a separate terminal, switch Settings to **Sandbox web**, and run a scan. Review each source's final state and note the timeout, HTTP 500, quota, and malformed response reasons.
4. **2:20–3:20** Open Findings. The name-only page and same-name different-city decoy should remain `needs_confirmation` and out of the score. Choose **Yes**, **No**, or **Not sure**, then inspect the classification reason.
5. **3:20–4:30** Open a finding with an exact URL. Enter a recipient you know, review the takedown draft, and mark it requested. Show the scheduled 14-day follow-up date in Remediation and the local Demo Outbox message. The reminder alert appears when due. Nothing is emailed.
6. **4:30–5:20** Resolve a confirmed finding and show its score reduction. Open the audit log in Settings.
7. **5:20–6:00** Demonstrate **Delete my data** with a disposable demo account. The account is removed, personal rows are erased, and one deletion audit tombstone remains in its local data file.

## Pre-demo checklist and fallbacks

The authoring session did not run tests, builds, servers, audits, or browser checks. Verify locally before presenting:

```bash
python -m sandbox.server
pytest tests/test_auth.py tests/test_sandbox_e2e.py -v
pytest tests/ -v
cd Frontend && npm run build
```

| If this happens | Do this |
| --- | --- |
| Sandbox server unavailable | Switch to `cached`; reseed the demo account with `python -m backend.seed_team --reset --member 1`. |
| Face model unavailable | Skip face matching and use text findings. The model may need a first-run local download. |
| A live connector lacks a key or fails | Show its `unconfigured` or `failing` state; use `hybrid` or `cached`. |
| The token expires | Sign in again. |
| The browser cannot reach the backend | Confirm the backend is listening on `127.0.0.1:8000` and Vite on `localhost:5173`. |

Do not put real personal data or real recipients in the fake web demo. The user-provided public-figure photos are local testing fixtures and are gitignored; do not redistribute them from this repository. Run this on a local machine; the simple in-process rate limiter and local SQLite setup are for demonstration.
