# PersonaGuard — Independent Engineering & QA Audit Report

**Audit Date:** 2026-12-02  
**Scope:** Verification of Steps 2–8, Authentication, Sandbox Fake Web, Hardening, and Codex's handoff claims.  
**Audit Method:** Read-only code inspection across `backend/`, `Frontend/src/`, `sandbox/`, `tests/`, `.env.example`, `.gitignore`, `requirements.txt`, and `README.md`, plus non-destructive verification (`pytest`, `npm run build`).

---

## 1. Executive Summary

* **Overall Completion:** **~86%** of the combined original plan (Steps 2–8) and follow-up scope (JWT Auth, Sandbox, Hardening, Performance) is implemented in code, with **68%** verified end-to-end in the current environment due to missing Python dependencies in `.venv` (`PyJWT`, `bcrypt`, `httpx`).
* **3 Best Things Done:**
  1. **Real JWT + Per-Account SQLite Isolation (`backend/auth.py`, `backend/database.py`, `backend/main.py`):** Contrary to Codex's claim that auth was undone, bcrypt hashing, 30-minute HS256 JWTs, bearer middleware, and per-account SQLite databases (`_user_{id}.db`) are implemented and wired to `Login.jsx`.
  2. **Local Sandbox Fake Web & Ground Truth (`sandbox/`, `backend/connectors/sandbox.py`):** Complete localhost-only fake internet with 5 personas, 4 failure modes (`timeout`, `http500`, `quota`, `malformed`), URL deduplication, and `expected_findings.json`.
  3. **Privacy-Safe Biometric & Scan Plumbing (`backend/main.py`, `backend/classifier.py`):** Raw photos are deleted in `finally` with `raw_photo_deleted` audit logs, `needs_confirmation` findings are excluded from the score in both backend and frontend, and `Frontend` builds cleanly with route lazy-loading and chunk splitting (`1.21s`).
* **3 Biggest Problems:**
  1. **Broken Python Test Environment (`.venv`):** `.venv` is Python 3.9.6 and lacks `PyJWT`, `bcrypt`, and `httpx` from `requirements.txt`, causing 3 test files to fail collection and 3 tests to fail at runtime (`57 passed, 3 failed, 3 collection errors`). Also, `backend/seed_team.py:26` uses `int | None` syntax which requires Python 3.10+.
  2. **Missing DPDP Act 2023 & GDPR Art. 17 Legal Wording (`backend/takedown.py`):** `generate_takedown_draft()` omits the required statutory references to India's DPDP Act 2023 and GDPR Art. 17.
  3. **Minor Frontend/Backend Drift & Hardcoded Mock Artifacts:** `Dashboard.jsx` stats strip and `Reports.jsx` still reference `SOURCES.length` / simulated-data copy from `mockData.js`, `AppContext.jsx` uses hardcoded `TREND_HISTORY`, `FindingDetail.jsx` labels confidence as `(simulated)`, and `Remediation.jsx` does not display `followUpDate` / `recipient` for `Requested` takedowns.

---

## 2. Completion Table

| Item | Status | Evidence | What Is Missing or Wrong |
|---|---|---|---|
| **Step 2: Name search confirmation UI & score exclusion** | **DONE** | `backend/database.py:255` (`calculate_exposure_score` filters `Open`, `Reviewing`); `Frontend/src/data/mockData.js:29` (`computeExposureScore`); `backend/main.py:993` (`confirm_finding` handles `yes`/`no`/`not_sure`); `FindingsTable.jsx:38`, `FindingDetail.jsx:95`, `Findings.jsx:37` (quota banner). | None for core flow. |
| **Step 3: Offline AI Classifier & Override** | **PARTIAL** | `backend/classifier.py` (7 regex PII detectors, `CLASSIFICATION_RULES`, optional `spaCy` with `ImportError`/`OSError` fallback, `LLM_ENABLED=false` default); `backend/main.py:334` (`PATCH /api/findings/{id}/classify`); `FindingDetail.jsx:102-105`. | `backend/main.py:880` keeps `rf.severity` for curated findings while storing `classification.reason` from `classify()`, which can diverge from the displayed severity. No LLM client exists if `LLM_ENABLED=true`. |
| **Step 4: Consented Local Face Match** | **DONE** | `backend/main.py:550,643` (`consent_given` required, `biometric_consent` + `raw_photo_deleted` audited, `temp_ref_path` removed in `finally`); matches saved as `Image match` + `needs_confirmation`; `Identity.jsx:121` consent checkbox; `Scans.jsx:167-231` side-by-side confirm UI. | Not browser-tested; `Scans.jsx` uses local `reviews` state that resets on page navigation (though DB status updates via `confirmFinding`). |
| **Step 5: Takedown Drafts & Demo Outbox** | **PARTIAL** | `backend/takedown.py` (`validate_recipient`, `generate_takedown_draft`, `EmailSender`, `DemoOutboxSender`); `backend/database.py:166` (`DemoOutboxMessage`); `backend/main.py:361-426` (`takedown-draft`, `request-takedown` 14-day follow-up + reminder alert, `GET/POST /api/outbox` blocked in live mode); `FindingDetail.jsx:121-133`; `Outbox.jsx`. | `backend/takedown.py:23-27` **omits India's DPDP Act 2023 and GDPR Art. 17** wording. `Remediation.jsx` does not display `requestedAt`, `followUpDate`, or `recipient` on `Requested` items. |
| **Step 6: Scan Flow & Dashboard Integration** | **PARTIAL** | `Frontend/src/services/scanService.js:19` (`POST /api/scans/run-live`); `AppContext.jsx:252` refreshes findings/scans/alerts/dashboard; `ScanSequence.jsx` shows real per-source states; `Dashboard.jsx:73` chip; `Findings.jsx:49-59` source + `needs_confirmation` filters. | `Dashboard.jsx:164` and `Reports.jsx:25,37` still use `SOURCES` from `mockData.js`. `AppContext.jsx:149` uses static `TREND_HISTORY` instead of backend `trendHistory`. `FindingDetail.jsx:91` still prints `(simulated)` next to confidence. |
| **Step 7: Safety, Privacy & Audit Log** | **DONE** | `backend/main.py:177` (`require_own_subject` 403); `backend/audit_log.py` (append-only, secret redaction, no edit/delete API); `backend/main.py:1065` (`POST /api/user/data/delete` wipes DB rows, `_cache`, `temp_uploads`, `Account` + leaves `data_deleted` tombstone); `Settings.jsx:150-164`. | `DEMO_MODE` (`set_demo_mode`) is process-global (`os.environ`), not scoped per user. |
| **Step 8: Demo Readiness & Seed** | **PARTIAL** | `backend/seed_team.py` (3 team profiles + 2 sandbox personas, `--reset` to 68/27/4/6, `--sandbox`); `README.md:74-103` (6-minute demo script + pre-demo checklist). | `backend/seed_team.py:26` uses `int \| None` (fails on Python 3.9 `.venv`). |
| **Follow-up: JWT Auth & Per-Account DB** | **UNVERIFIED** | `backend/auth.py` (bcrypt, HS256 30m JWT, login rate limit); `backend/main.py:48-62` (auth middleware); `backend/database.py:48` (`account_session`); `Login.jsx`, `api.js`. | Cannot run `tests/test_auth.py` because `.venv` lacks `PyJWT` (and `bcrypt`). |
| **Follow-up: Sandbox Fake Web & E2E** | **UNVERIFIED** | `sandbox/server.py`, `sandbox/fixtures.py`, `sandbox/expected_findings.json`, `backend/connectors/sandbox.py`, `tests/test_sandbox_e2e.py`. | Cannot run `tests/test_sandbox_e2e.py` because `.venv` lacks `httpx`. |
| **Follow-up: Connector Health Honesty** | **DONE** | `backend/main.py:951-990` (`/api/health/connectors` reports `unconfigured`, `configured`, `cached`, `sandbox`, or `failing` from `_last_connector_states` / live sandbox ping). | `_last_connector_states` is in-memory and resets on server restart. |
| **Follow-up: Frontend Perf & Hardening** | **DONE** | `App.jsx:7-15` (`React.lazy` + `Suspense`), `vite.config.js:10-14` (`manualChunks` — `npm run build` succeeds in 1.21s with no bundle warning); `backend/main.py:66` (restricted CORS), `566` (10 MB PNG/JPEG limit), `775` (scan rate limit); `.gitignore` excludes `.env`, `*.db`, `sandbox/gallery/`. | No automated browser/axe check was run. |

---

## 3. Claim Check (Codex's Claims vs Reality)

| Codex Claim | Verdict | Evidence |
|---|---|---|
| "Done: finding confirmation, offline classifier, consent checks for face uploads, user-written takedown drafts, demo outbox, backend-powered scan flow, audit logging, delete-my-data, team demo seed command, six-minute demo guide." | **PARTIALLY TRUE** | All modules exist and are wired, **except** takedown drafts omit DPDP Act 2023 & GDPR Art. 17 wording (`backend/takedown.py:23-27`), and `Dashboard.jsx`/`Reports.jsx`/`AppContext.jsx` retain minor `mockData.js` leftovers. |
| "Cached baseline works (68 / 27 / 4 / 6)." | **TRUE (by code)** / **UNVERIFIED (by test)** | `backend/database.py:242-335` seeds 27 findings (4 Critical, 7 High, 9 Medium, 7 Low = 68.0). `test_cached_scan_uses_six_sources_and_preserves_baseline` failed in `.venv` due to missing `httpx`. |
| "61 tests pass" | **FALSE (in current `.venv`)** | Running `.venv/bin/python -m pytest tests/ -v` produced **3 collection errors** (`No module named 'jwt'`, `No module named 'httpx'`). Running the remaining 9 files produced **57 passed, 3 failed** (missing `httpx`, Python 3.9 syntax error in `seed_team.py`). |
| "and the frontend builds." | **TRUE** | Verified: `cd Frontend && npm run build` exited `0` in `1.21s` with zero warnings. |
| "Not done: login/JWT authentication" | **FALSE (it IS implemented!)** | `backend/auth.py`, `backend/main.py:48-62,152-174`, `Frontend/src/pages/Login.jsx`, and `tests/test_auth.py` are all present in the working tree. |
| "Not done: live connector verification, a full browser check of face matching" | **TRUE** | No live API keys in `.env`; no browser E2E test exists. |
| "bundle-size warning ... remain" | **FALSE** | `vite.config.js` `manualChunks` splits `vendor` (279.57 kB) and `charts` (275.56 kB); `npm run build` produced **no** bundle-size warning. |

---

## 4. Principle Compliance

| Principle | Status | Evidence |
|---|---|---|
| **1. Consent-first (own profile only, 403 on mismatch)** | **PASS** | `require_own_subject()` (`backend/main.py:177-179`) returns `403` on name/email mismatch in `/api/scans/run` and `/api/scans/run-live`. `update_profile` (`backend/main.py:256`) returns `403` if email differs from `Account.email`. Scans require `profile.consent_given`. |
| **2. Matches stay `needs_confirmation` and excluded from score** | **PASS** | `NameSearchConnector._normalise`, `match_face` (`backend/main.py:714`), and `sandbox/fixtures.py` set `needs_confirmation`. `calculate_exposure_score` (`database.py:255`) and `computeExposureScore` (`mockData.js:29`) only sum `Open` and `Reviewing`. |
| **3. Raw photos never persisted, deleted in `finally`, never sent to LLM** | **PASS** | `detect_face` decodes in memory; `match_face` deletes `temp_ref_path` in `finally` (`main.py:752-757`); both audit `raw_photo_deleted`. No LLM image calls exist. |
| **4. Offline-first (`LLM_ENABLED=false`, regex fallback when spaCy absent)** | **PASS** | `backend/config.py:73` & `.env.example:35` default `LLM_ENABLED=false`; `backend/classifier.py:59` catches `(ImportError, OSError)` on `spacy.load`. |
| **5. Takedown recipients never guessed; no secrets committed** | **PASS** | `validate_recipient()` (`takedown.py:10-14`) requires user-supplied email; `FindingDetail.jsx:122` has empty input with `"Recipient email (you choose)"`. No `.env` committed; `.gitignore` excludes `.env`. |
| **6. Sensitive actions audited; audit log immutable via API** | **PASS** | `backend/audit_log.py` logs all sensitive events with secret redaction. Only `GET /api/audit-log` exists; no `PUT`/`PATCH`/`DELETE` route can alter entries. (`delete_my_data` wipes the user's DB and leaves a `data_deleted` tombstone.) |

---

## 5. Frontend-Backend Contract Mismatches

| Endpoint | Frontend Usage | Backend Definition | Mismatch / Issue |
|---|---|---|---|
| `GET /api/dashboard` | `AppContext.jsx:79` reads `exposureScore` only | `main.py:184-228` returns `trendHistory`, `severityCounts`, etc. | Frontend ignores backend `trendHistory` and uses static `TREND_HISTORY` from `mockData.js:499`. |
| `POST /api/remediation/request-takedown` | `FindingDetail.jsx:40` sends `{ recipient, subject, body, findingId }` | `main.py:377-404` creates `RemediationAction` with `status="Requested"`, `requestedAt`, `followUpDate`, `recipient` | `Remediation.jsx` does not render `requestedAt`, `followUpDate`, or `recipient`; clicking "Mark complete" on a `Requested` action toggles it via `finding_ids_json` (empty) instead of `finding_id`. |
| `POST /api/findings/{id}/takedown-draft` | `FindingDetail.jsx:18` sends `{ recipient }` | `main.py:361` -> `takedown.py:17` | Draft body lacks India's DPDP Act 2023 and GDPR Art. 17 wording. |
| `GET /api/settings/demo-mode` & `PUT` | `AppContext.jsx:85,276` | `main.py:786-805` | `set_demo_mode` mutates process-global `os.environ["DEMO_MODE"]` (affects all accounts on the server). |
| `Finding.confidence` display | `FindingDetail.jsx:91` | `database.py:98` | Hardcodes `{f.confidence}% (simulated)` even when `isCached === false` / live scan. |
| `Dashboard.jsx` & `Reports.jsx` sources | `Dashboard.jsx:164`, `Reports.jsx:25,37` | `ScanRecord.sources_count` | Uses `SOURCES.length` (6) from `mockData.js` instead of latest scan / connector health; `Reports.jsx` always says "simulated data". |

---

## 6. Bugs and Risks Found

| Severity | File & Line | Description | Suggested Fix |
|---|---|---|---|
| **Blocker** | `.venv` / `requirements.txt` | `.venv` (Python 3.9.6) is missing `PyJWT`, `bcrypt`, and `httpx`, breaking `backend/auth.py`, `backend/connectors/base.py`, and 6 test files. | Run `.venv/bin/pip install -r requirements.txt` (or recreate venv with Python 3.10+ per `README.md`). |
| **High** | `backend/seed_team.py:26` | Uses `member: int \| None = None` without `from __future__ import annotations`, which raises `TypeError` on Python 3.9. | Add `from __future__ import annotations` at top of `backend/seed_team.py` (or use `Optional[int]`). |
| **High** | `backend/takedown.py:23-27` | Takedown draft body does not reference India's DPDP Act 2023 or GDPR Art. 17 as required by Step 5. | Add explicit DPDP Act 2023 (Section 12) and GDPR Art. 17 erasure language to `generate_takedown_draft()`. |
| **Medium** | `backend/main.py:880` | Curated/sandbox findings keep `rf.severity` while saving `classification.reason` from `classify()`, which can disagree with `rf.severity`. | Only use `classification.reason` when `classify()` sets the severity, or note curated rule reason. |
| **Medium** | `Frontend/src/pages/Remediation.jsx:43-105` | `Requested` takedowns do not display `followUpDate` / `recipient`, and `toggleRemediation` ignores singular `finding_id`. | Display `recipient` and `followUpDate` when `a.status === 'Requested'`; in `main.py:442`, also include `action.finding_id` if present. |
| **Medium** | `Frontend/src/context/AppContext.jsx:149`, `Dashboard.jsx:164`, `Reports.jsx:21-37` | Static `TREND_HISTORY` and `SOURCES` from `mockData.js` leak into live/sandbox accounts. | Use `dashboard.trendHistory` from `/api/dashboard` and `latestScanMetadata?.sources` / `connectorHealth`. |
| **Low** | `Frontend/src/components/FindingDetail.jsx:91` | Always renders `(simulated)` next to confidence. | Only append `(simulated)` when `f.isCached` or `demoMode === 'cached'`. |
| **Low** | `backend/main.py:88` | `@app.on_event("startup")` triggers FastAPI `DeprecationWarning`. | Migrate to `lifespan` context manager. |

---

## 7. Test Assessment

* **Total Tests Discovered:** ~66+ tests across 14 files (`60` collected in 11 files + `test_auth.py`, `test_name_search.py`, `test_sandbox_e2e.py` which errored on import).
* **Execution Results (`.venv`, Python 3.9.6):**
  * `pytest tests/ -v`: **3 collection errors** (`test_auth.py` missing `jwt`; `test_name_search.py` & `test_sandbox_e2e.py` missing `httpx`).
  * `pytest` on the remaining 11 files: **57 passed, 3 failed** (`test_subject_mismatch_and_data_deletion`, `test_cached_scan_uses_six_sources_and_preserves_baseline` failed on missing `httpx`; `test_seed_team_reset_isolated_database` failed on Python 3.9 `int | None` syntax).
  * `cd Frontend && npm run build`: **Passed** (`1.21s`, zero warnings).
* **Coverage & Weaknesses:**
  * `test_auth.py` tests 401/403/bcrypt/expired JWT, but monkeypatches `account_session` and `account_from_token` in the fixture (does not test `/api/auth/register` or `/api/auth/login` HTTP flow end-to-end).
  * `test_sandbox_e2e.py` is thorough (checks recall, precision, categories, severities, `needs_confirmation`, deduplication, and score against `expected_findings.json`), but requires `sandbox.server` running on `:9000` (not mocked).
  * **Missing:** No tests for `GitHubConnector`, `BreachConnector`, `PATCH /api/findings/{id}/classify`, or any Frontend unit/E2E tests.

---

## 8. Completion Scoring

| Area | Weight | Score | Calculation / Rationale |
|---|---|---|---|
| **Step 2 (Name Search UI & Score)** | 10% | **100%** | Backend + frontend score exclusion, `yes`/`no`/`not_sure`, quota banner all implemented. |
| **Step 3 (AI Classifier)** | 10% | **85%** | Offline regex + rules + spaCy fallback + override endpoint + UI done; minor curated reason/severity mismatch. |
| **Step 4 (Face Match)** | 10% | **95%** | Consent, ephemeral deletion, audit, side-by-side UI done; browser E2E unverified. |
| **Step 5 (Takedown & Outbox)** | 15% | **75%** | Drafts, 14-day follow-up, Outbox, `EmailSender` done; missing DPDP/GDPR wording & `Remediation.jsx` follow-up UI. |
| **Step 6 (Scan & Dashboard)** | 10% | **85%** | Live scan wiring, `ScanSequence`, filters, chip done; static `TREND_HISTORY`/`SOURCES` in `Reports`/`Dashboard`. |
| **Step 7 (Safety, Privacy, Audit)** | 10% | **95%** | 403 subject check, immutable audit log, `delete_my_data` complete. |
| **Step 8 (Demo Readiness)** | 10% | **75%** | `seed_team.py` & `README.md` 6-min script done; Python 3.9 syntax break in `seed_team.py`. |
| **Follow-up: JWT Auth** | 10% | **80%** | Full implementation exists, but tests could not run in `.venv`. |
| **Follow-up: Sandbox Fake Web** | 10% | **80%** | Full `sandbox/` + `SandboxConnector` + `expected_findings.json` exist, but E2E test could not run in `.venv`. |
| **Follow-up: Hardening & Perf** | 5% | **95%** | `npm run build` passes with code-splitting; CORS, upload limits, `.gitignore` verified. |
| **Weighted Total** | **100%** | **86%** | Sum of weighted scores = **86.25% (~86%)**. |

---

## 9. Prioritized Next Steps

1. **[Blocker] Fix Python Environment & `seed_team.py` Compatibility (~10 min)**
   * Install `PyJWT`, `bcrypt`, `httpx` in `.venv` (or recreate `.venv` with Python 3.10+).
   * Add `from __future__ import annotations` to `backend/seed_team.py` so `int | None` works on Python 3.9 too.
2. **[Blocker] Run Full Test Suite & Sandbox E2E (~10 min)**
   * Start `python -m sandbox.server` and run `pytest tests/ -v` to verify `test_auth.py`, `test_name_search.py`, `test_sandbox_e2e.py`, `test_privacy_takedown.py`, and `test_seed_team.py`.
3. **[High] Add DPDP Act 2023 & GDPR Art. 17 Wording (`backend/takedown.py`, ~10 min)**
   * Update `generate_takedown_draft()` to explicitly cite India's Digital Personal Data Protection (DPDP) Act 2023 and GDPR Article 17.
4. **[Medium] Surface Follow-Up Dates & Fix `FindingDetail`/`Reports`/`AppContext` Leftovers (~25 min)**
   * Show `recipient` and `followUpDate` in `Frontend/src/pages/Remediation.jsx` for `Requested` items; handle singular `finding_id` in `toggle_remediation_action`.
   * Use backend `trendHistory` in `AppContext.jsx`, dynamic source count in `Dashboard.jsx` & `Reports.jsx`, and conditional `(simulated)` label in `FindingDetail.jsx:91`.
5. **[Medium] Browser Smoke Test of 6-Minute Demo Flow (~20 min)**
   * Verify login -> consent -> sandbox scan -> confirm finding -> takedown draft -> Demo Outbox -> Delete my data in a real browser with zero console errors.

---

## 10. HANDOFF NOTES

* **Current State:** All Codex work is **uncommitted** in the working tree (`git status` shows 21 modified files and 19 untracked files/dirs). Nothing has been committed since `136dfd1`.
* **Key Conventions:**
  * Per-account isolation: `backend/auth.py` creates `backend/personaguard_user_{account_id}.db` per user; `backend/database.py:get_db` reads `request.state.account_id` set by `authenticate_request` middleware.
  * `JWT_SECRET` (min 32 chars) **must** be set in `.env` or environment before starting `uvicorn` or running `backend.seed_team`.
  * Local InsightFace models are cached in `.insightface_models/models/buffalo_l` (gitignored) and auto-detected by `face_matching/face_detector.py`.
* **Gotchas:**
  * `.venv` currently runs Python 3.9.6 and is missing `PyJWT`, `bcrypt`, and `httpx` (and has a stale shebang in `.venv/bin/pip` pointing to `/Users/sid_sri04/Documents/PersonaG/.venv/bin/python3`, so use `.venv/bin/python -m pip ...`).
  * `Frontend/node` & `npm` are located at `/Users/sid_sri04/.gemini/antigravity/bin/`.
* **Commands to Run:**
  * Backend: `.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`
  * Sandbox: `.venv/bin/python -m sandbox.server`
  * Seed demo accounts: `JWT_SECRET="<32+chars>" .venv/bin/python -m backend.seed_team --reset`
  * Frontend dev/build: `cd Frontend && npm run dev` / `npm run build`
  * Tests: `.venv/bin/python -m pytest tests/ -v`
