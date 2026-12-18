<p align="center">
  <img src="https://raw.githubusercontent.com/sty-re/styr-homeassistant/main/.github/symbol.svg" width="88" alt="Styr for Home Assistant">
</p>

<h1 align="center">Styr for Home Assistant</h1>

This repository provides both the **Home Assistant App** and the **Home Assistant Custom Integration** for [Styr](https://github.com/sty-re/styr), a self-hosted household web app for shopping lists, pantry inventory, meal planning, and recipes.

Full German documentation (installation, options, direct HTTPS access, entities, actions, events, Assist, and troubleshooting) is available at [docs.sty.re/home-assistant](https://docs.sty.re/home-assistant/).

## Contents

- `styr/` — Home Assistant App (runs Styr with a bundled PostgreSQL 18 database, Ingress sidebar panel, hot backups, AppArmor profile, and automatic Supervisor discovery).
- `custom_components/styr/` — Home Assistant Custom Integration (connects to Styr via `/api/v1/` with real-time SSE updates, two-way shopping list to-do, editable meal plan calendar, sensors, recipe image, events, actions, and Assist support).

## Installing the Home Assistant App

[![Open your Home Assistant instance and show the Styr app.](https://my.home-assistant.io/badges/supervisor_addon.svg)](https://my.home-assistant.io/redirect/supervisor_addon/?addon=caed59fb_styr&repository_url=https%3A%2F%2Fgithub.com%2Fsty-re%2Fstyr-homeassistant)

The button adds this repository to your Home Assistant and opens Styr in the App Store. Install it, enable **Show in sidebar**, and start the app.

Without the button:

1. In Home Assistant, go to **Settings → Apps → App Store**.
2. Open the menu (⋮) in the top right and select **Repositories**.
3. Add this repository URL:
   ```text
   https://github.com/sty-re/styr-homeassistant
   ```
4. Install **Styr**, enable **Show in sidebar**, and start the app.

On first start, the app creates a dedicated system API key (without creating a user row, so opening Styr in the sidebar signs you in as the first account even with the default `ha_ingress_registration: invited`), copies `custom_components/styr` into `/config/custom_components/styr`, and announces itself via Supervisor discovery. After the first start, restart Home Assistant once and confirm the discovered **Styr** integration under **Settings → Devices & Services**.

See [styr/DOCS.md](styr/DOCS.md) or [docs.sty.re/home-assistant](https://docs.sty.re/home-assistant/) for configuration options, direct HTTPS access (for the iPhone home-screen PWA, Web Push, and shareable invite links), and backup/restore details.

## Installing the Integration via HACS (External Styr Instance)

If you already run Styr outside of Home Assistant (for example with Docker Compose) or prefer managing integration updates through HACS:

1. If using the Styr app, disable `install_integration` in the app configuration first.
2. [![Open your Home Assistant instance and open Styr in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=sty-re&repository=styr-homeassistant&category=integration) or open **HACS** in Home Assistant, open the menu (⋮), and select **Custom repositories**.
3. Add `https://github.com/sty-re/styr-homeassistant` with category **Integration**.
4. Download **Styr** and restart Home Assistant.
5. Go to **Settings → Devices & Services → Add Integration → Styr** and enter your Styr URL and an API key with scope `haushalt` (created in Styr under **Einstellungen → Kurzbefehle**).

## License

AGPL-3.0-or-later, like Styr itself. See [LICENSE](LICENSE).
