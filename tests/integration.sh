#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
python3 tests/ports.py
random_hex() { python3 -c 'import secrets; print(secrets.token_hex(32))'; }
token=$(random_hex)
project="desk-dev-test-${token:0:16}"
DB_NAME="test_${token:0:16}"
POSTGRES_PASSWORD=$(random_hex)
API_DB_PASSWORD=$(random_hex)
JWT_SECRET=$(random_hex)
E2E_PASSWORD=$(random_hex)
export JWT_SECRET E2E_PASSWORD
export DB_NAME POSTGRES_PASSWORD API_DB_PASSWORD
compose=(docker compose -p "$project" --env-file /dev/null -f compose.yaml --profile test)
echo "Projeto de teste $project"
cleanup() {
    local status=$?
    trap - EXIT
    trap '' INT TERM HUP
    if ! "${compose[@]}" down; then
        echo "Confira o projeto $project" >&2
        if [[ $status == 0 ]]; then status=1; fi
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
trap 'exit 129' HUP

"${compose[@]}" config -q
if [[ ${1:-} != --fail-after-db ]]; then "${compose[@]}" build; fi
"${compose[@]}" up -d --wait db
db=$("${compose[@]}" ps -q db)
[[ -n "$db" && -z "$(docker port "$db")" ]]
[[ "$(docker network inspect --format '{{.Internal}}' "${project}_internal")" == true ]]
docker volume inspect "${project}_data" >/dev/null
if [[ ${1:-} == --fail-after-db ]]; then
    echo "Falha deliberada após inicialização do banco"
    exit 73
fi
run() { "${compose[@]}" run --no-deps --rm -T "$@"; }
run migrate upgrade head
run migrate downgrade base
tables=$("${compose[@]}" exec -T db psql -U postgres -d "$DB_NAME" -Atc \
    "SELECT count(*) FROM pg_tables WHERE schemaname='public' AND tablename <> 'alembic_version'")
[[ "$tables" == 0 ]]
run migrate upgrade head
run migrate check
run -e E2E_PASSWORD -v "$PWD/examples/tickets.json:/examples/tickets.json:ro" tests
"${compose[@]}" up -d --force-recreate --wait db
after=$("${compose[@]}" ps -q db)
[[ -n "$after" && "$db" != "$after" && -z "$(docker port "$after")" ]]
persisted=$("${compose[@]}" exec -T db psql -X -U postgres -d "$DB_NAME" -Atc \
    "SELECT count(*) FROM tickets t JOIN ticket_events e ON t.id=e.ticket_id
     WHERE t.title='Registro persistente' AND e.sequence=1 AND e.action='create'
     AND e.actor_id=t.requester_id AND e.at=t.created_at")
[[ "$persisted" == 1 ]]
echo "Chamado e evento inicial persistiram após recriação."
"${compose[@]}" up -d --wait api frontend
[[ "$("${compose[@]}" port api 8000)" == "127.0.0.1:8010" ]]
[[ "$("${compose[@]}" port frontend 8080)" == "127.0.0.1:5175" ]]
python3 - <<'PY'
import json
from http.client import HTTPConnection

def get(port, path):
    client = HTTPConnection("127.0.0.1", port, timeout=8)
    try:
        client.request("GET", path)
        response = client.getresponse()
        assert response.status == 200
        return response.read()
    finally:
        client.close()

for port in (8010, 5175):
    assert json.loads(get(port, "/health")) == {"status": "ok"}
assert b'id="root"' in get(5175, "/")
print("API, banco, HTML e proxy disponíveis.")
PY

python3 tests/http_flow.py

if [[ ${GITHUB_ACTIONS:-false} == true || ${CHECK_BROWSER:-0} == 1 ]]; then
    export CHROME_BIN="${CHROME_BIN:-$(command -v google-chrome || command -v chromium)}"
    [[ -x "$CHROME_BIN" ]]
    (cd frontend && npm ci --no-audit --no-fund --ignore-scripts && node session.mjs)
fi
"${compose[@]}" logs --no-color api frontend db | python3 tests/check_logs.py
