# Local fake web

This package serves **invented text data and user-provided local face fixtures** at `http://localhost:9000`. Start it from the repository root with `python -m sandbox.server`; it uses Python's standard library and no Docker. It binds to `127.0.0.1`.

`sandbox/fixtures.py` defines five invented personas: three demo members, `zero@example.invalid` (no exposures), and `collision@example.invalid` (the same display name as member one, but a different person and city). `/social/*`, `/directory/*`, `/news/*`, and `/forum/*` use different HTML layouts. `/api/breach?email=...` is a fake breach lookup. `/api/fail/{timeout,http500,quota,malformed}` supplies failure cases. The directory listing for member one also appears in the forum index to test URL de-duplication.

`expected_findings.json` contains the exact URLs, categories, severities, confirmation flags, and exposure scores expected after a sandbox scan of an empty persona database. Name-only and collision pages require confirmation and stay out of the score. The fake PAN-style string in the forum is deliberately invented. Source errors should be shown as failed or skipped; they should not become findings.

To load clean persona accounts, set `JWT_SECRET` in `.env`, then run `python -m backend.seed_team --reset --sandbox`. Set `DEMO_MODE=sandbox` in `.env` before starting the backend, or choose **Sandbox web** in Settings. Give scan consent in My Identity before scanning.

## Face fixtures

The user supplied 36 photos across the Shah Rukh Khan, Ranbir Kapoor, and Amitabh/Shahid folders. The existing Shah Rukh Khan files remain where they were. Ten new single-person portraits were copied to `sandbox/gallery/candidates/` with clear names; fifteen new group scenes were copied to `sandbox/gallery/groups/`. New copies were re-encoded as JPEGs without EXIF/GPS metadata and kept at or below 1024 pixels on the longest edge. The original downloads were not changed.

`gallery_manifest.json` records each photo's source, displayed subject, resolution, detected face count, and role. It is metadata only. The backend uses only the ten curated single-person portraits for sandbox matching. Group scenes, including the existing Shah Rukh Khan group photos, remain visible in `/gallery` but are excluded from matching. Each image has a local `/gallery/item/...` page and a caption. All image bytes are under gitignored `sandbox/gallery/`; they are **local testing photos only** and are never sent to a third-party face API or LLM. Do not commit or redistribute them.

The unchanged InsightFace cosine threshold is **0.45**. The local measurements are in `similarity_results.json`: seven distinct same-person portrait comparisons scored from **0.4818 to 0.7928**; thirty cross-person comparisons scored from **-0.0599 to 0.1272**. Same-file scores of 1.0 are listed separately and do not count as evidence of accuracy. There is no second single-person Shah Rukh Khan portrait in the supplied set, so this fixture currently has only a reference and cross-person decoys. These measurements are for this photo set, not a general accuracy claim.
