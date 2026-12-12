#!/usr/bin/env bash
set -euo pipefail
umask 077

root="$(cd "$(dirname "$0")/.." && pwd)"
env_file="${1:?Usage: backup_drcloudy_postgres.sh ENV_FILE BACKUP_DIRECTORY}"
backup_dir="${2:?Usage: backup_drcloudy_postgres.sh ENV_FILE BACKUP_DIRECTORY}"
mkdir -p -- "$backup_dir"
tmp="$(mktemp -- "$backup_dir/drcloudy-$(date -u +%Y%m%dT%H%M%SZ)-XXXXXXXX.partial")"
trap 'rm -f -- "$tmp"' EXIT

compose=(docker compose --env-file "$env_file" --project-name drcloudy
         -f "$root/docker-compose.yml" -f "$root/docker-compose.drcloudy.yml"
         --profile drcloudy)
"${compose[@]}" exec -T postgres sh -c 'exec pg_dump --format=custom -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$tmp"
"${compose[@]}" exec -T postgres pg_restore --list < "$tmp" >/dev/null

backup="${tmp%.partial}.dump"
mv -- "$tmp" "$backup"
printf '%s\n' "$backup"
