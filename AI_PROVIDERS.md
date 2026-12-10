# AI providers

WhiteKit uses one optional provider and one API key, with an optional second model on that provider. `off` is the default. Provide a current model identifier from the provider console. Model names, quotas, regional access, and pricing change independently of WhiteKit releases.

| Provider | Environment key | API contract |
| --- | --- | --- |
| Gemini | `GEMINI_API_KEY` | [Generate content](https://ai.google.dev/api/generate-content) |
| OpenRouter | `OPENROUTER_API_KEY` | [Chat completions and authentication](https://openrouter.ai/docs/api/reference/overview) |
| Groq | `GROQ_API_KEY` | [OpenAI-compatible API](https://console.groq.com/docs/api-reference) |
| OpenAI | `OPENAI_API_KEY` | [Chat Completions](https://platform.openai.com/docs/api-reference/chat/create) |
| Anthropic | `ANTHROPIC_API_KEY` | [Messages API](https://platform.claude.com/docs/en/api/messages) |
| Ollama | No key | [Local chat API](https://docs.ollama.com/api/chat) |

Cloud providers also accept `AI_API_KEY` as an alternative. OpenRouter and Groq expose compatible chat interfaces. Gemini uses its native generate-content endpoint, Anthropic uses Messages, and Ollama uses its local chat endpoint. Remote destinations are fixed provider origins. The Ollama endpoint is configurable on loopback.

## Start with free or local use

For Ollama, use a locally installed model that fits your memory and set `provider="ollama"`, `model`, and the loopback origin. Keep `local_only=true`. Cloud model keys are created in the provider's console. For an eligible free tier, check the console's quota and billing settings before creating a key. Choose an explicitly free model on OpenRouter. For other cloud providers, use a project or account that cannot incur paid charges if you require a strict zero-charge guarantee. The CLI cannot inspect your provider's billing plan.

Enable cloud reviews deliberately by setting `local_only=false`. Use `whitekit review preview-notes notes.json` to inspect the redacted notes before running `whitekit review advisory … --approve-external`. The input is a selected analyst notes document with a `notes` array. Raw sources, evidence attachments, and database records stay local. The advisory output is a verdict with issue kinds and note indexes.

Paid use requires `free_only=false`, `billing="paid"`, both token prices, and a positive monthly ceiling. Unknown usage stays reserved. Cost values use conservative estimates and are not a billing statement. The CLI never reroutes to another named provider or model when a request fails. A manually selected provider-managed free router may route within its free catalog.
