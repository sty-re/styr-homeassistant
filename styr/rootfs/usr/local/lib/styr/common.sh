#!/usr/bin/env bash
# Shared helper functions for Styr Home Assistant app scripts.

styr_set_log_level() {
    local level="info"
    if bashio::config.has_value 'log_level'; then
        level="$(bashio::config 'log_level')"
    fi
    bashio::log.level "${level}"
}

styr_database_url() {
    local pw_file="/data/secrets/db_password"
    local encoded
    encoded="$(node -e 'process.stdout.write(encodeURIComponent(require("node:fs").readFileSync(process.argv[1], "utf8").trim()))' "${pw_file}")"
    printf 'postgres://styr:%s@127.0.0.1:5432/styr' "${encoded}"
}
