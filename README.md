# Styr for Home Assistant

This repository provides both the **Home Assistant App** and the **Home Assistant Custom Integration** for [Styr](https://github.com/Subnet-Zero/styr), a self-hosted household web app for shopping lists, pantry inventory, meal planning, and recipes.

## Contents

- `styr/` — Home Assistant App (runs Styr with a bundled PostgreSQL 18 database, Ingress sidebar panel, hot backups, and automatic Supervisor discovery).
- `custom_components/styr/` — Home Assistant Custom Integration (connects to Styr via `/api/v1/` with real-time SSE updates, shopping list to-do, sensors, calendar, services, and Assist support).

## Installing the Home Assistant App

1. In Home Assistant, go to **Settings → Apps → App Store**.
2. Open the menu (⋮) in the top right and select **Repositories**.
3. Add this repository URL:
   ```text
   https://github.com/subnet-zero/styr-homeassistant
   ```
4. Install and start **Styr**.

By default, the app copies the bundled `styr` custom integration into `/config/custom_components/styr` on startup and announces itself via Supervisor discovery. After the first start, restart Home Assistant once and confirm the discovered **Styr** integration under **Settings → Devices & Services**.

See [styr/DOCS.md](styr/DOCS.md) for full configuration options, direct HTTPS access for the iPhone home-screen app and Web Push, and backup/restore details.

## Installing the Integration via HACS (External Styr Instance)

If you already run Styr outside of Home Assistant (for example with Docker Compose), you only need the custom integration:

1. Open **HACS** in Home Assistant.
2. Open the menu (⋮) and select **Custom repositories**.
3. Add `https://github.com/subnet-zero/styr-homeassistant` with category **Integration**.
4. Download **Styr** and restart Home Assistant.
5. Go to **Settings → Devices & Services → Add Integration → Styr** and enter your Styr URL and an API key with scope `haushalt` (created in Styr under **Einstellungen → Kurzbefehle**).
