# syntax=docker/dockerfile:1

ARG STYR_IMAGE=ghcr.io/sty-re/styr:0.2.0
ARG BUILD_FROM=ghcr.io/home-assistant/base:3.24

FROM ${STYR_IMAGE} AS styr

FROM ${BUILD_FROM}

ARG BUILD_ARCH=amd64
ARG BUILD_VERSION=0.2.0.1

ENV NODE_ENV=production \
    TZ=Europe/Berlin

# icu-data-full: Without it, Node only knows English and writes every date the
# American way.
# hadolint ignore=DL3018
RUN apk add --no-cache \
        icu-data-full \
        nodejs-current \
        postgresql18 \
        postgresql18-client \
        su-exec \
        tzdata \
    && addgroup -g 1001 styr \
    && adduser -D -u 1001 -G styr styr \
    && mkdir -p /app /run/postgresql /usr/share/styr/custom_components \
    && chown styr:styr /app \
    && chown postgres:postgres /run/postgresql

WORKDIR /app

COPY --from=styr --chown=styr:styr /app/build ./build
COPY --from=styr --chown=styr:styr /app/node_modules ./node_modules
COPY --from=styr --chown=styr:styr /app/drizzle ./drizzle
COPY --from=styr --chown=styr:styr /app/package.json ./package.json
COPY --from=styr --chown=styr:styr /app/src/lib/server/db/migrate.ts ./src/lib/server/db/migrate.ts

# Bundle the Home Assistant custom integration from this repository for optional installation.
COPY custom_components/styr /usr/share/styr/custom_components/styr

# Install s6-overlay services and helper scripts.
COPY styr/rootfs /

RUN chmod 0755 \
        /usr/local/bin/styr-backup-pre \
        /usr/local/bin/styr-backup-post \
        /usr/local/bin/styr-install-integration \
        /usr/local/bin/styr-ensure-api-key.mjs \
        /etc/s6-overlay/scripts/init-styr.sh \
        /etc/s6-overlay/scripts/init-database.sh \
        /etc/s6-overlay/scripts/discovery.sh \
        /etc/s6-overlay/s6-rc.d/postgres/run \
        /etc/s6-overlay/s6-rc.d/postgres/finish \
        /etc/s6-overlay/s6-rc.d/styr/run \
        /etc/s6-overlay/s6-rc.d/styr/finish

EXPOSE 3000

HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD ["curl", "--fail", "--silent", "--output", "/dev/null", "http://127.0.0.1:3000/gesundheit"]

LABEL \
    io.hass.name="Styr" \
    io.hass.description="Self-hosted household web app for shopping list, pantry, meal plan, and recipes" \
    io.hass.arch="${BUILD_ARCH}" \
    io.hass.type="addon" \
    io.hass.version="${BUILD_VERSION}" \
    org.opencontainers.image.title="Styr Home Assistant App" \
    org.opencontainers.image.description="Self-hosted household web app for shopping list, pantry, meal plan, and recipes" \
    org.opencontainers.image.source="https://github.com/sty-re/styr-homeassistant" \
    org.opencontainers.image.licenses="AGPL-3.0-or-later" \
    org.opencontainers.image.version="${BUILD_VERSION}"
