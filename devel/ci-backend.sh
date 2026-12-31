#!/usr/bin/env bash
# GitHub-hosted Linux runner 用。開発DB用のボリュームや接続設定を使わない。
set -euo pipefail
cd "$(dirname "$0")/.."
unset CALIBOO_DATABASE_URL CALIBOO_DATABASE_URL_FILE CALIBOO_DB_PASSWORD_FILE CALIBOO_SHARED
unset CALIBOO_TEST_DATABASE_URL CALIBOO_DEMO_SEED
export CALIBOO_DB_PORT=55432
PGPASSWORD="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export PGPASSWORD
project="caliboo-ci-${GITHUB_RUN_ID:-local}-$$"
compose() {
  docker compose -p "$project" --env-file deploy/docker/compose-vars -f deploy/docker/compose.yaml "$@"
}
cleanup() {
  compose down --volumes --remove-orphans
}
trap cleanup EXIT
compose up -d --wait --wait-timeout 120 db
if [[ -n "${BASE_SHA:-}" && "$BASE_SHA" != 0000000000000000000000000000000000000000 ]]; then
  python devel/ci_migrate.py "$BASE_SHA"
fi
python -m caliboo_api.migrate upgrade
python -m caliboo_api.migrate upgrade
python -m caliboo_api.migrate check
python devel/poc_takeuchi/sql/run.py
python -m pytest --disable-socket .codex/hooks/ devel/test_package.py devel/poc_takeuchi/users/
(
  cd backend
  python -m pytest --disable-socket tests/unit/ --cov=caliboo_api --cov=src/caliboo_api --cov-report=term-missing --cov-fail-under=95
  python -m pytest --disable-socket tests/integration/
)
left="$(compose exec -T db psql -U caliboo_test -d caliboo_test -Atc \
  "SELECT count(*) FROM pg_namespace WHERE nspname LIKE 'test_%'")"
[[ "$left" == 0 ]] || { echo "テスト用スキーマが残っています" >&2; exit 1; }
