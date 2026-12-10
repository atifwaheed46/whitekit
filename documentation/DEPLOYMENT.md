# Deployment and recovery

```mermaid
flowchart LR
    U[Review team] --> T[Private TLS gateway]
    T --> A[Non-root app container]
    A --> D[(PostgreSQL internal network)]
    W[Maintenance worker] --> D
    A --> M[Optional model API]
    W --> N[Optional Telegram API]
```

The deployment binds the app to loopback by default. Expose it through a private TLS gateway with request limits and access controls. The backend rate limiter is per process. The evidence upload cap is 5 MiB, plus multipart envelope overhead. Limit gateway bodies to 6 MiB. Use one maintenance worker. The worker marks expired jobs, resolves unconfirmed requests, and advances the notification outbox.

Telegram delivery is disabled by default. Set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to enable fixed notices for workflow events. The worker applies retry backoff and tracks delivery. A connection loss after Telegram accepts a message can produce a duplicate retry because the remote API does not provide an idempotency key.

Back up PostgreSQL with a custom-format `pg_dump` and encrypt the backup. Keep the evidence key separately in controlled secret storage. Restore to a fresh database using `pg_restore`, apply migrations, then verify login, scope decisions, and integrity by downloading a known evidence record. Allow-list only required provider endpoints at the deployment gateway if egress control is available.
