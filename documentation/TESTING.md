# Testing

From `backend` run `pytest -q`, `ruff check .`, `ruff format --check .`, and `pyright`. Set `TEST_POSTGRES_URL` to a dedicated PostgreSQL database to run the same integration suite with PostgreSQL. It must permit the test process to create and remove isolated schemas.

From `frontend` run `npm ci`, `npm test`, and `npm run build`. The build also checks TypeScript types.

The tests exercise session access, CSRF, stale and excluded scope, emergency stop, timeouts, independent review attribution, evidence encryption and integrity, report exports, approval gating, and payment recording. Provider and Telegram tests use intercepted responses. All case evidence in tests is synthetic.

For a browser smoke test, start a disposable demo build and install Playwright with Chromium. Run `python scripts/browser_smoke.py` from the repository root. Set `CONSOLE_TEST_URL` for a different local address, `CHROMIUM_PATH` to use an installed Chromium executable, and `BROWSER_SCREENSHOTS` to retain screenshots. The script checks desktop and mobile navigation, job form access, case filtering, evidence download, and review controls.

The backend integration suite was exercised on SQLite and PostgreSQL 16. Provider and Telegram calls used intercepted traffic. Docker Compose configuration is included and the Docker build requires a Docker host.
