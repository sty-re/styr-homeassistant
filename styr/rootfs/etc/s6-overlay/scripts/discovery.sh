#!/command/with-contenv bashio
# Waits for Styr to pass its health check, then publishes a Supervisor discovery message
# for service "styr" so the Home Assistant integration offers one-click setup.
set -euo pipefail

# shellcheck source=/dev/null
source /usr/local/lib/styr/common.sh
styr_set_log_level

if [[ -z "${SUPERVISOR_TOKEN:-}" ]]; then
    bashio::log.info "SUPERVISOR_TOKEN is not set; skipping Supervisor discovery."
    exit 0
fi

KEY_FILE="/data/secrets/discovery_api_key"
if [[ ! -s "${KEY_FILE}" ]]; then
    bashio::log.warning "Discovery API key file (${KEY_FILE}) missing; skipping discovery."
    exit 0
fi

bashio::log.info "Waiting for Styr HTTP server before publishing Supervisor discovery..."
healthy=0
deadline=$((SECONDS + 60))
while (( SECONDS < deadline )); do
    if curl --fail --silent --max-time 3 --output /dev/null http://127.0.0.1:3000/gesundheit; then
        healthy=1
        break
    fi
    sleep 1
done

if [[ "${healthy}" -ne 1 ]]; then
    bashio::log.warning "Styr did not respond on /gesundheit within 60s; skipping Supervisor discovery."
    exit 0
fi

SUPERVISOR_API="${SUPERVISOR_API:-http://supervisor}"
api_key="$(tr -d '\r\n' < "${KEY_FILE}")"

app_host="$(styr_self_info hostname)"
if [[ -z "${app_host}" ]]; then
    app_host="$(hostname)"
    bashio::log.debug "Falling back to container hostname '${app_host}' for discovery."
fi

payload="$(jq -nc \
    --arg host "${app_host}" \
    --arg api_key "${api_key}" \
    '{service: "styr", config: {host: $host, port: 3000, api_key: $api_key}}')"

# A cold Supervisor can be temporarily unavailable. Repeating the same
# discovery message is idempotent. Keep this optional oneshot bounded.
for attempt in 1 2 3; do
    if response="$(curl --fail --silent --max-time 5 \
        -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
        -H "Content-Type: application/json" \
        -d "${payload}" \
        "${SUPERVISOR_API}/discovery")" &&
        uuid="$(jq -er '.data.uuid | strings | select(length > 0)' <<< "${response}" 2>/dev/null)"; then
        bashio::log.info "Published Supervisor discovery for service 'styr' (host=${app_host}, port=3000, uuid=${uuid})."
        exit 0
    fi
    if (( attempt < 3 )); then
        sleep 2
    fi
done
bashio::log.warning "Failed to publish Supervisor discovery after three attempts. Restart the app to retry."
