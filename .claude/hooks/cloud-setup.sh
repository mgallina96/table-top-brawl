#!/usr/bin/env bash
# SessionStart hook: prepares a Claude Code cloud session (claude.ai/code, `claude --cloud`) for this repo.
# Local sessions exit at once. The cloud VM has uv and Node but not Python 3.14 or the project's packages.
[ "$CLAUDE_CODE_REMOTE" = "true" ] || exit 0
set -euo pipefail
cd "${CLAUDE_PROJECT_DIR:-.}"
uv python install 3.14
uv sync
command -v openspec >/dev/null || npm install -g @fission-ai/openspec@1.2.0 --no-audit --no-fund
if [ -f web/client/package-lock.json ]; then
    (cd web/client && npm ci --no-audit --no-fund)
fi
