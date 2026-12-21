# Workspaces and Resuming

Whitekit uses workspaces to store scan state, logs, prompts, and deliverables. Workspaces allow interrupted or failed runs to resume without re-running completed agents.

## How Workspaces Work

- Every run creates a workspace.
- Auto-named workspaces use the target hostname and a session ID, such as `example-com_whitekit-1771007534808`.
- `npx` mode stores workspaces in `~/.whitekit/workspaces/`.
- Source-build mode stores workspaces in `./workspaces/`.
- Use `-w <name>` to give a run a custom name.
- To resume a run, pass the same workspace name with `-w`.
- Each agent's progress is checkpointed so resumed runs can skip completed work.
- Resuming a `partial` scan retries only the agents that failed. Whitekit then writes the report again so it includes the retried results, so finding numbers and wording can differ from the previous report.
- The final report is surfaced at the workspace root as `Security-Assessment-Report.pdf` and `Security-Assessment-Report.md`. Run internals — deliverables, logs, prompts, and session state — live under a hidden `.whitekit/` directory.

> [!NOTE]
> The URL must match the original workspace URL when resuming. Whitekit rejects mismatched URLs to prevent cross-target contamination.

## Examples

Start with a named workspace:

```bash
npx whitekit start -u https://example.com -r /path/to/repo -w my-audit
```

Resume the same workspace:

```bash
npx whitekit start -u https://example.com -r /path/to/repo -w my-audit
```

Resume an auto-named workspace:

```bash
npx whitekit start -u https://example.com -r /path/to/repo -w example-com_whitekit-1771007534808
```

List running and completed scans:

```bash
npx whitekit scans
```

Source-build equivalents:

```bash
./whitekit start -u https://example.com -r /path/to/repo -w my-audit
./whitekit start -u https://example.com -r /path/to/repo -w example-com_whitekit-1771007534808
./whitekit scans
```
