# API

API responses use JSON unless a file is requested. Sign in with `POST /api/session`. Send the returned session cookie with every request and send the returned `csrf` value as `X-CSRF-Token` on authenticated mutations. Invalid workflow transitions return 409. Scope or role denial returns 403. Emergency stop returns 423 for gated actions.

| Area | Routes |
| --- | --- |
| Session | `GET/POST/DELETE /api/session` |
| Dashboard | `GET /api/overview`, `GET /api/catalog`, `GET /healthz` |
| Programs and policy | `POST /api/programs`, `POST /api/programs/{id}/rules`, `POST /api/authorizations`, `POST /api/authorizations/{id}/revoke`, `PUT /api/control` |
| Intake | `POST /api/engines/software/assets`, `POST /api/engines/web/assets` |
| Jobs | `POST /api/jobs`, `POST /api/jobs/{id}/actions`, `PUT /api/jobs/{id}/authorization` |
| Findings | `GET/POST /api/findings`, `GET /api/findings/{id}`, `POST /api/findings/{id}/reviews` |
| Evidence | `POST /api/findings/{id}/evidence` with multipart `file` and `description`, `GET /api/evidence/{id}/file` |
| Reports | `POST /api/findings/{id}/report`, `GET /api/reports/{id}/export/{md\|html\|pdf}` |
| Disclosures and rewards | `POST /api/findings/{id}/submission`, `POST /api/submissions/{id}/status`, `POST /api/submissions/{id}/payments` |
| Research notes | `POST /api/memory` |
| Advisory models | `GET /api/agents`, `POST /api/agents/{id}/configuration`, `POST /api/agents/{id}/checks` |
| Lists | `GET /api/records/{collection}?offset=0&limit=100` |

The list endpoint covers programs, rules, assets, authorizations, jobs, evidence, reviews, reports, submissions, payments, memory, audit, notifications, and agent-runs. The API accepts at most 200 records per list request. Payload schemas live in `backend/app/schemas.py`.
