#!/command/with-contenv bashio
# Waits for PostgreSQL, ensures role/database, restores backup dump if present,
# runs Styr Drizzle migrations, and ensures the Supervisor discovery API key exists.
set -euo pipefail

# shellcheck source=/dev/null
source /usr/local/lib/styr/common.sh
styr_set_log_level

PGDATA="/data/postgres"
DUMP_FILE="/data/backup/styr.dump"

bashio::log.info "Waiting for PostgreSQL 18 to accept connections..."
ready=0
for _ in $(seq 1 60); do
    if su-exec postgres pg_isready -q -h /run/postgresql -U postgres; then
        ready=1
        break
    fi
    sleep 1
done

if [[ "${ready}" -ne 1 ]]; then
    bashio::log.fatal "PostgreSQL 18 did not become ready within 60 seconds."
    exit 1
fi

db_password="$(tr -d '\r\n' < /data/secrets/db_password)"

# Ensure the styr role exists with the password stored in /data/secrets/db_password.
su-exec postgres psql -v ON_ERROR_STOP=1 -h /run/postgresql -U postgres -d postgres \
    --set=pw="${db_password}" <<'SQL'
SELECT CASE
    WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'styr')
    THEN format('ALTER ROLE styr WITH LOGIN PASSWORD %L', :'pw')
    ELSE format('CREATE ROLE styr WITH LOGIN PASSWORD %L', :'pw')
END
\gexec
SQL

# Ensure the styr database exists and is owned by styr.
su-exec postgres psql -v ON_ERROR_STOP=1 -h /run/postgresql -U postgres -d postgres <<'SQL'
SELECT 'CREATE DATABASE styr OWNER styr'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'styr')
\gexec
ALTER DATABASE styr OWNER TO styr;
SQL

# Restore from hot-backup dump if present (placed here by Home Assistant restore).
if [[ -s "${DUMP_FILE}" ]]; then
    bashio::log.notice "Restoring Styr database from ${DUMP_FILE}..."
    # A dump somebody copied here by hand may belong to root
    chown postgres:postgres "${DUMP_FILE}"
    su-exec postgres pg_restore \
        --single-transaction \
        --clean \
        --if-exists \
        --no-owner \
        --no-privileges \
        --role=styr \
        -h /run/postgresql \
        -U postgres \
        -d styr \
        "${DUMP_FILE}"
    rm -f "${DUMP_FILE}"
    rm -rf "${PGDATA}.pre-restore"
    bashio::log.notice "Styr database restore completed successfully."
fi

DATABASE_URL="$(styr_database_url)"
export DATABASE_URL

bashio::log.info "Running Styr database migrations..."
(
    cd /app
    su-exec styr node --experimental-strip-types /app/src/lib/server/db/migrate.ts
)

bashio::log.info "Ensuring Home Assistant discovery API key..."
node /usr/local/bin/styr-ensure-api-key.mjs
