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
for _ in $(seq 1 60); do
    if curl --fail --silent --output /dev/null http://127.0.0.1:3000/gesundheit; then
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

app_host=""
if self_info="$(curl --fail --silent --show-error \
    -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
    "${SUPERVISOR_API}/addons/self/info" 2>/dev/null)"; then
    app_host="$(jq -r '.data.hostname // empty' <<< "${self_info}")"
fi

if [[ -z "${app_host}" ]]; then
    app_host="$(hostname)"
    bashio::log.debug "Falling back to container hostname '${app_host}' for discovery."
fi

payload="$(jq -nc \
    --arg host "${app_host}" \
    --arg api_key "${api_key}" \
    '{service: "styr", config: {host: $host, port: 3000, api_key: $api_key}}')"

if response="$(curl --fail --silent --show-error \
    -X POST \
    -H "Authorization: Bearer ${SUPERVISOR_TOKEN}" \
    -H "Content-Type: application/json" \
    -d "${payload}" \
    "${SUPERVISOR_API}/discovery" 2>&1)"; then
    uuid="$(jq -r '.data.uuid // "unknown"' <<< "${response}" 2>/dev/null || echo "unknown")"
    bashio::log.info "Published Supervisor discovery for service 'styr' (host=${app_host}, port=3000, uuid=${uuid})."
else
    bashio::log.warning "Failed to publish Supervisor discovery message: ${response}"
fi
