#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

# Apenas o nome aleatório sai do fluxo de logs para as consultas de auditoria.
verify() {
    local expected=$1 status=0 project label containers networks
    shift
    project=$(bash tests/integration.sh "$@" | while IFS= read -r line; do
        printf '%s\n' "$line" >&2
        if [[ $line == "Projeto de teste "* ]]; then
            printf '%s\n' "${line##* }"
        fi
    done) || status=$?
    [[ "$project" =~ ^desk-dev-test-[0-9a-f]{16}$ ]] || return 1
    label="label=com.docker.compose.project=$project"
    containers=$(docker ps -aq --filter "$label")
    networks=$(docker network ls -q --filter "$label")
    [[ -z "$containers" && -z "$networks" ]]
    docker volume inspect "${project}_data" >/dev/null
    echo "$project saiu com $status, sem contêineres ou redes e com volume preservado."
    if [[ $status != "$expected" ]]; then
        echo "Esperado $expected, recebido $status" >&2
        if (( status != 0 )); then exit "$status"; fi
        exit 1
    fi
}

verify 73 --fail-after-db
verify 0
