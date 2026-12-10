# Security and privacy

Run WhiteKit as a single trusted local OS user. Protect the workspace with OS permissions and disk encryption. SQLite metadata includes asset names, paths, findings, and authorization details. Source files, evidence, detailed review notes, rule snapshots, and report bodies use authenticated encryption. Treat exported copies as plaintext private files.

Import checks run after scope authorization. ZIP paths and sizes are checked and member bytes stream from an in-memory archive into encrypted records. Directory files are opened with no-follow file descriptors, and suspected secrets in selected source files cause rejection. Secret detection is heuristic. Imported files are inert evidence. Use authorized source artifacts whose provenance and version you can establish.

Network calls occur only for explicitly requested model review and notification commands. Remote model calls require approval for selected redacted notes. Provider requests have fixed destinations and no tools. Model replies produce bounded advisory records and lack authority to change findings, validation, scope, or report approvals.

Use `whitekit stop` to block new gated actions. Reserve provider usage before dispatch. Interruptions preserve reservations for calls whose usage could not be confirmed. Already dispatched requests cannot be recalled. Human validation records observed impact and evidence. Final report export rechecks scope, evidence approval, and the current report revision.

Report security problems through a private contact channel. Keep unpublished findings, credentials, and personal evidence out of public issues and Git commits.
