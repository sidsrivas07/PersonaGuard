# Local fake web

This package serves **invented data only** at `http://localhost:9000`. Start it from the repository root with `python -m sandbox.server`; it uses Python's standard library and no Docker. It binds to `127.0.0.1`.

`sandbox/fixtures.py` defines five invented personas: three demo members, `zero@example.invalid` (no exposures), and `collision@example.invalid` (the same display name as member one, but a different person and city). `/social/*`, `/directory/*`, `/news/*`, and `/forum/*` use different HTML layouts. `/api/breach?email=...` is a fake breach lookup. `/api/fail/{timeout,http500,quota,malformed}` supplies failure cases. The directory listing for member one also appears in the forum index to test URL de-duplication.

`expected_findings.json` contains the exact URLs, categories, severities, confirmation flags, and exposure scores expected after a sandbox scan of an empty persona database. Name-only and collision pages require confirmation and stay out of the score. The fake PAN-style string in the forum is deliberately invented. Source errors should be shown as failed or skipped; they should not become findings.

To load clean persona accounts, set `JWT_SECRET` in `.env`, then run `python -m backend.seed_team --reset --sandbox`. Set `DEMO_MODE=sandbox` in `.env` before starting the backend, or choose **Sandbox web** in Settings. Give scan consent in My Identity before scanning.

## Face fixtures

The user supplied a portrait and ten JPEG candidate photos in a folder named `Shah Rukh Khan`. They are copied locally to `sandbox/gallery/reference.jpg` and `sandbox/gallery/candidates/`. This directory is gitignored so the photos are not committed. The server exposes `/gallery` for visual inspection, and the backend uses these candidates in sandbox mode. The reference portrait must be uploaded manually through My Identity with the required consent checkbox. Do not infer a successful match from a filename; review the actual similarity and confirm or reject it manually. These are user-provided public-figure images, not invented identities, and the project does not assert rights or consent for redistribution.
