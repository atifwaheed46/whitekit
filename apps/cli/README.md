# Whitekit CLI

The `whitekit` CLI configures credentials, starts isolated scans, monitors Temporal workflows, and manages workspaces.

## Quick start

```bash
npx whitekit setup
npx whitekit start -u https://your-app.example -r /path/to/your-repo
```

The CLI pulls the Whitekit worker image, starts the local Temporal infrastructure, mounts the target repository read-only, and writes reports to a named workspace.

## Commands

```bash
whitekit setup
whitekit start -u <url> -r <repo> [options]
whitekit status [<workspace>]
whitekit logs [<workspace>]
whitekit scans
whitekit stop [<workspace>]
whitekit reset
whitekit version
whitekit help
```

Local development uses `./whitekit` from the repository root.

## Documentation

- [Project README](../../README.md)
- [AI providers](../../docs/ai-providers.md)
- [Configuration](../../docs/configuration.md)
- [Platforms](../../docs/platforms.md)
- [Workspaces](../../docs/workspaces.md)

## License

GNU Affero General Public License v3.0. See [LICENSE](../../LICENSE).
