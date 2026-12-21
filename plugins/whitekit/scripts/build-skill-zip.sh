#!/usr/bin/env bash
# Package skills/whitekit as a standalone skill zip for Claude.ai / Claude Desktop upload
# (Customize > Skills) or for copying into ~/.claude/skills, ~/.codex/skills, etc.
# Usage: plugins/whitekit/scripts/build-skill-zip.sh [output.zip]
set -euo pipefail
plugin_dir="$(cd "$(dirname "$0")/.." && pwd)"
out="${1:-$plugin_dir/dist/whitekit-skill.zip}"
mkdir -p "$(dirname "$out")"
out="$(cd "$(dirname "$out")" && pwd)/$(basename "$out")"
rm -f "$out"
(cd "$plugin_dir/skills" && zip -qr -X "$out" whitekit -x '*.DS_Store')
echo "wrote $out"
