# Whitekit plugin

Run Whitekit, an open-source AI pentester and supply-chain security tool, from your coding agent. The
plugin ships one skill, `whitekit`, that drives the Whitekit CLI through the
agent's shell: it checks prerequisites, scopes the target, validates model
access and login, starts, monitors, and stops scans, then reads the report and
helps fix the findings. It contains no MCP server and no hooks.

One folder serves Claude Code (and the Claude desktop app's Code tab), ChatGPT
and Codex, Grok Build, and Cursor.

## Requirements

- A client that can run shell commands. Without one (for example a chat app),
  the skill gives the user commands to run in their own terminal.
- Node.js **22 or newer** with npx.
- Docker installed and running.
- Model provider credentials configured by the user with
  `npx whitekit@latest setup` in their own terminal, or exported in the
  shell that runs Whitekit. The skill never asks for or handles a key.

Installing the plugin does not install these prerequisites.

## Install

The `--sparse` flags below download only the marketplace index and this plugin
instead of the whole repository. Without them, Codex downloads the full
repository history when the marketplace is added and again on its first update.

### Claude Code

```sh
claude plugin marketplace add atifwaheed46/whitekit --sparse .claude-plugin plugins/whitekit
claude plugin install whitekit@whitekit
```

### ChatGPT desktop app and Codex CLI

```sh
codex plugin marketplace add atifwaheed46/whitekit --sparse .agents/plugins --sparse plugins/whitekit
codex plugin add whitekit@whitekit
```

The ChatGPT desktop app reads the same marketplace. Whitekit is marked
Desktop only because it runs local programs.

### Grok Build

```sh
grok plugin install 'atifwaheed46/whitekit#plugins/whitekit' --trust
```

This installs the plugin folder directly.

### Cursor

Copy `plugins/whitekit/` into `~/.cursor/plugins/local/whitekit/`, reload Cursor,
and confirm the skill appears in Customize.

### Skill only (Claude.ai, other agents)

`scripts/build-skill-zip.sh` packages `skills/whitekit/` as a standalone zip.
Upload it in Claude under Customize > Skills, or unzip it into any agent's
skills folder (for example `~/.claude/skills/` or `.agents/skills/`). In
Claude.ai chat the skill runs in a sandbox without Docker, so it guides the user
through running the commands locally.

## Layout

```text
plugins/whitekit/
  plugin.json                     portable manifest (Agent Plugins 1.0.0) with OpenAI listing metadata
  .claude-plugin/plugin.json      Claude Code and Grok manifest, with directory listing fields
  .cursor-plugin/plugin.json      Cursor manifest
  skills/whitekit/SKILL.md         the skill
  skills/whitekit/references/      bundled docs (llms.txt, llms-full.txt) and a config template
  assets/                         square icon (directory listings, composer) and wordmark (Cursor, Grok)
  evals/                          safety eval cases for `claude plugin eval`
  scripts/sync-docs.sh            refresh the bundled docs from the repo root (--check to verify)
  scripts/build-skill-zip.sh      package the standalone skill zip
```

Marketplace indexes live at the repository root: `.claude-plugin/marketplace.json`
(Claude Code, Grok), `.agents/plugins/marketplace.json` (ChatGPT, Codex), and
`.cursor-plugin/marketplace.json` (Cursor).

## Maintenance

- The bundled `llms.txt` and `llms-full.txt` are copies of the
  repository-root originals, with relative links rewritten to absolute GitHub
  URLs so they resolve inside the skill folder. Run `scripts/sync-docs.sh`
  after the root docs change. CI runs `scripts/sync-docs.sh --check` on every
  pull request that touches them (`.github/workflows/plugin-docs-check.yml`)
  and fails when the copies are out of date.
- Keep `version` the same in `plugin.json`, `.claude-plugin/plugin.json`, and
  `.cursor-plugin/plugin.json`.
- Validate before release:

```sh
claude plugin validate ./plugins/whitekit
claude plugin validate ./.claude-plugin/marketplace.json
claude plugin eval ./plugins/whitekit --runs 3 --no-publish
```

Manifest validation does not prove client compatibility or a successful scan.
Confirm in each client that the skill is discovered and can run the CLI.

## Safety

Whitekit actively exploits the target. The skill requires the user to confirm
authorization and a non-production target before the first scan, never runs
`reset` or `setup`, never handles provider keys, and uses `--exp-php2shell`
only when the user asks for it by name. These rules are instructions to the
agent, not independent enforcement. Findings need human review, and an empty
report does not prove an application is secure. The full safety guide is in
`skills/whitekit/references/llms-full.txt` (from `docs/safety.md`).
