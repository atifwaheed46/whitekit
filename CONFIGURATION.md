# Configuration

Copy `config.example.toml` to the workspace's `config.toml`. Missing settings use conservative defaults. `whitekit config` shows effective nonsecret configuration.

| Setting | Purpose |
| --- | --- |
| `scope_max_days` | Maximum lifetime for a rules attestation and its authorizations |
| `max_files`, `max_file_bytes`, `max_artifact_bytes` | Limits for local input and decompressed ZIP entries |
| `ai.provider`, `ai.model`, `ai.review_model` | One provider and an optional second model on that provider |
| `ai.ollama_endpoint` | HTTP loopback origin for a local service |
| `ai.local_only`, `ai.free_only`, `ai.billing` | Outbound and billing policy |
| `ai.max_daily_requests`, `ai.max_daily_tokens`, `ai.max_monthly_micros` | Persistent UTC request, token, and estimated cost limits |
| `ai.input_micros_per_million`, `ai.output_micros_per_million` | Provider prices in millionths of a US dollar per million tokens |
| `ai.timeout_seconds`, `ai.max_attempts`, `ai.min_interval_seconds` | Bounded request behavior |
| `ai.max_context_bytes`, `ai.max_output_tokens`, `ai.max_agent_iterations` | Context and generation limits, with one model review per invocation |
| `ai.redact_terms` | Additional literal strings to redact from selected notes |

Set secrets through the OS environment or a local secret manager. The app reads environment variables directly. `.env.example` lists available names. `WHITEKIT_HOME` selects the workspace and `WHITEKIT_KEY` can supply a 32-byte URL-safe base64 key.

## Discord, Telegram, and email

In Discord, open the channel settings and choose **Integrations → Webhooks → New Webhook**. Copy the webhook URL into the `DISCORD_WEBHOOK_URL` environment variable and run `whitekit notify test`. Treat the URL like a password.

Telegram accepts `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. SMTP uses `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, and `SMTP_TO`, with optional `SMTP_USERNAME` and `SMTP_PASSWORD`. SMTP requires STARTTLS. `whitekit notify send` delivers queued status notices. Payloads contain event labels and opaque IDs. Delivery attempts are bounded, and duplicate queue entries for the same event, ID, and destination collapse to one.
