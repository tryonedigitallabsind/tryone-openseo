# Contributing

1. Open an issue first for larger changes.
2. Set up the project as described in the README.
3. Add or update tests with every behaviour change.
4. Run `ruff check . && mypy app && pytest` in `backend/`, and `npm run typecheck && npm test && npm run build` in `frontend/`.

Rules:

- Every outgoing request must go through `app/security/netguard.py`.
- No paid APIs, telemetry or third-party services for core features.
- Never show made-up data. A check that could not run must say so.
- A new check needs: an entry in `app/audit/checks.py`, its detection, a test, and honest wording
  that separates observations from best practice.
- Schema changes: `alembic revision --autogenerate -m "describe change"`, then review the file.

By contributing you agree that your work is released under the MIT licence.
