# Troubleshooting

| Symptom | What to check |
| --- | --- |
| Workspace key check failed | Use the 32-byte key created at setup or its original `WHITEKIT_KEY` value. The key cannot be reconstructed from the database. |
| Import blocked | Check the exact grant, current rule revision, expiry, permitted type, and npm manifest. Renew the grant for the same artifact when rules change. |
| ZIP rejected | Prepare a smaller clean ZIP with ordinary paths, unique members, and regular files. Check for suspected credentials in source. |
| Final export blocked | Confirm current human validation, documented reporting eligibility, an authorized version, and explicit approval of the latest revision. |
| Quota or budget blocked | Check `whitekit costs`, the configured UTC limits, and the provider's own quota. No automatic model or provider change occurs. |
| Discord or email failed | Check the configured endpoint, credentials, recipient, and network access. Run `whitekit notify test` after correcting settings. |
| SQLite busy or stopped | Wait for an import to finish. Review the reason for an emergency stop before using `whitekit resume`. |
