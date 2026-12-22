# Supply-chain preflight

The optional supply-chain preflight checks third-party npm and pnpm packages before the main Whitekit
pentest starts. It is disabled by default and does not change existing scans.

## Modes

### Detect only

```yaml
supply_chain:
  enabled: "true"
  mode: "detect"
```

Detect-only mode:

- Reads `package.json`, `package-lock.json`, and `pnpm-lock.yaml`
- Reads registry lifecycle-script metadata
- Reports suspicious lifecycle scripts
- Does not modify the repository
- Continues to the normal Whitekit scan

This is the recommended first mode.

### Detect and remove

```yaml
supply_chain:
  enabled: "true"
  mode: "detect-and-remove"
```

Detect-and-remove mode:

- Runs the same detection
- Creates a temporary mutable copy under the workspace
- Removes only confirmed malicious **direct** dependencies
- Uses `--ignore-scripts` for package-manager operations
- Rewrites the lockfile without executing package scripts
- Verifies the package is absent
- Uses the repaired copy for the main pentest
- Stops the scan if repair cannot be verified

Transitive packages are reported but are not removed automatically. Automatic removal of a transitive
package requires a safe parent-package update or an explicit override, so the current implementation
leaves that decision to a human.

## Detection

The preflight uses deterministic checks:

- Lifecycle scripts from package metadata
- `preinstall`, `install`, `postinstall`, and `prepare` scripts
- Download-and-execute command patterns
- Reverse-shell patterns
- Credential or environment-variable access
- Shell, Node, PowerShell, and process-spawning commands
- File modification and destructive command patterns
- Lockfile install-script markers

The stage does not execute third-party package scripts.

The first version intentionally does not claim to detect every malicious package. A package is
reported as:

- `confirmed` — a strong command pattern was found
- `suspicious` — a risky command or credential/network pattern was found
- `needs-review` — the package has a lifecycle script or install-script marker

The AI model is not used for package classification.

## Safety

The supply-chain preflight is isolated from the existing pipeline:

- It is disabled unless `supply_chain.enabled` is `"true"`
- Detect-only mode never changes repository files
- Repair edits a temporary copy, never the original repository
- Package-manager lifecycle scripts are disabled
- The original repository remains mounted read-only
- The repaired copy is used only by the current scan
- A failed repair stops the scan instead of continuing with an unverified repository

## Reports

The report is written under the workspace:

```text
.whitekit/supply-chain/report.json
.whitekit/supply-chain/report.md
```

The report includes:

- Package name and version
- Direct/transitive status
- Evidence
- Confidence/status
- Recommended action
- Removal result
- Repair errors

## CI/CD usage

Use a scan config containing the supply-chain block:

```yaml
# supply-chain.yaml
supply_chain:
  enabled: "true"
  mode: "detect"
```

Run the scan in headless mode:

```bash
npx -y whitekit@latest start \
  -u https://staging.example.com \
  -r "$GITHUB_WORKSPACE" \
  -c ./supply-chain.yaml \
  --follow
```

The scan exits successfully when the pipeline completes, even if the supply-chain report contains
findings. Use the report or a separate CI policy to fail on a chosen severity/status.

## Limitations

The current implementation does not:

- Execute packages in a behavioral sandbox
- Query a dedicated malicious-package database
- Verify package provenance or attestations
- Detect every malicious package
- Automatically remove confirmed transitive packages
- Support Yarn lockfiles

Use a dedicated malware-aware package scanner for comprehensive supply-chain protection. Whitekit's
preflight is an additional, source-aware layer.
