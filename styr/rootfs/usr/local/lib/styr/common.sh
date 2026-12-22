#!/usr/bin/env bash
# Shared helper functions for Styr Home Assistant app scripts.

styr_set_log_level() {
    local level="info"
    if bashio::config.has_value 'log_level'; then
        level="$(bashio::config 'log_level')"
    fi
    bashio::log.level "${level}"
}

# Prints a field of this app as the Supervisor sees it, for example "slug" or
# "hostname". Prints nothing if there is no Supervisor to ask.
styr_self_info() {
    [[ -n "${SUPERVISOR_TOKEN:-}" ]] || return 0
    curl --fail --silent --max-time 10 \
        -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
        "${SUPERVISOR_API:-http://supervisor}/addons/self/info" 2>/dev/null \
        | jq -r --arg field "$1" '.data[$field] // empty' || true
}

# Does the dump come with a backup that has just been restored? Home Assistant
# copies the running cluster right after the dump, so its files look like those
# of a running server and are as old as the dump. A dump that stayed behind
# because a backup broke off sits next to a cluster that was shut down properly
# or kept running for longer. Loading that one would undo everything since.
styr_dump_is_from_restore() {
    local dump="$1" pgdata="$2" control state changed created
    control="$(TZ=UTC LC_ALL=C su-exec postgres pg_controldata -D "${pgdata}" 2>/dev/null || true)"
    state="$(sed -n 's/^Database cluster state: *//p' <<< "${control}")"
    if [[ "${state}" == "shut down" ]]; then
        return 1
    fi
    changed="$(sed -n 's/^pg_control last modified: *//p' <<< "${control}")"
    created="$(TZ=UTC su-exec postgres pg_restore --list "${dump}" 2>/dev/null | sed -n 's/^; *Archive created at \([0-9-]* [0-9:]*\).*/\1/p' || true)"
    changed="$(TZ=UTC date -D '%a %b %d %H:%M:%S %Y' -d "${changed}" +%s 2>/dev/null || true)"
    created="$(TZ=UTC date -d "${created}" +%s 2>/dev/null || true)"
    # Not readable: better load it. The cluster is kept until the app has started once more.
    if [[ -z "${changed}" || -z "${created}" ]]; then
        return 0
    fi
    (( changed - created <= 1800 ))
}

styr_database_url() {
    local pw_file="/data/secrets/db_password"
    local encoded
    encoded="$(node -e 'process.stdout.write(encodeURIComponent(require("node:fs").readFileSync(process.argv[1], "utf8").trim()))' "${pw_file}")"
    printf 'postgres://styr:%s@127.0.0.1:5432/styr' "${encoded}"
}
