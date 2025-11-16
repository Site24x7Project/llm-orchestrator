#!/usr/bin/env bash
# scripts/start_local.sh
# Simple helper to run the local docker-compose dev stack.
# Usage:
#   cp .env.example .env    # if you haven't already
#   chmod +x scripts/start_local.sh
#   ./scripts/start_local.sh

set -euo pipefail

# Move to repo root (assumes script run from project root or scripts/)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="${SCRIPT_DIR}/.."
cd "${REPO_ROOT}"

# Ensure .env exists
if [ ! -f .env ]; then
  echo ".env not found. Copying .env.example to .env"
  cp .env.example .env
fi

echo "Starting local stack with docker-compose..."
docker-compose -f infra/docker-compose.yml up --build
