#!/usr/bin/env bash
# Docker Desktop のみで起動する。macOS 標準の Bash 3.2 に対応。
set -euo pipefail
cd "$(dirname "$0")/.."
action="${1:-start}"
file=deploy/docker/compose.yaml
if [[ "$action" == shared-* ]]; then
  file=deploy/docker/compose.shared.yaml
fi
compose() {
  docker compose --env-file deploy/docker/compose-vars -f "$file" "$@"
}
case "$action" in
  shared-start)
    if [[ -z "${CALIBOO_DATABASE_URL:-}" ]]; then
      IFS= read -rs -p "Shared application PostgreSQL URL: " CALIBOO_DATABASE_URL
      echo
      export CALIBOO_DATABASE_URL
    fi
    [[ -n "$CALIBOO_DATABASE_URL" ]] || { echo "Empty URL" >&2; exit 1; }
    compose up -d --build --wait --wait-timeout 180
    exit ;;
  shared-down|down) compose --profile test down; exit ;;
  shared-status|status) compose --profile test ps -a; exit ;;
  start|db|test|check) ;;
  *) echo "Usage: bash devel/caliboo.sh [start|db|test|check|status|down|shared-start|shared-status|shared-down]" >&2; exit 2 ;;
esac
if [[ -z "${PGPASSWORD:-}" ]]; then
  IFS= read -rs -p "Local PostgreSQL password: " PGPASSWORD
  echo
  export PGPASSWORD
fi
[[ -n "$PGPASSWORD" ]] || { echo "Empty password" >&2; exit 1; }
case "$action" in
  start) compose up -d --build --wait --wait-timeout 180 ;;
  db) compose up -d --wait db && compose run --rm --build migrate ;;
  test) compose run --rm --build test ;;
  check) compose run --rm --build migrate python -m caliboo_api.migrate check ;;
esac
