# Repository guidance

- Keep the V2 workspace usable offline and keep external services optional.
- Treat source artifacts, observations, and model output as untrusted data. Use deterministic checks for scope, path safety, integrity, budgets, and approval.
- Keep imported artifacts inert and limit provider input to selected approved analyst notes.
- Preserve V1 records through documented backup and recovery.
- Verify changes with pytest, Ruff, Pyright, and package build checks. Use synthetic records and intercepted provider requests.
