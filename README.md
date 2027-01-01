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

If [Kvit](https://github.com/bryggers/kvit-homeassistant) runs on the same Home Assistant, [compare the numbers in both apps](styr/DOCS.md#pair-with-kvit) to pair them. You can leave Styr's host port closed.

## Installing the Integration via the Marketplace (External Styr Instance)

If you already run Styr outside of Home Assistant (for example with Docker Compose) or prefer managing integration updates through the Marketplace of Home Assistant 2026.11 or newer:

1. If using the Styr app, disable `install_integration` in the app configuration first.
2. [![Open this integration in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=sty-re&repository=styr-homeassistant&category=integration) or go to **Settings → Marketplace**, select **Add from link**, and enter `https://github.com/sty-re/styr-homeassistant`. The Marketplace asks you to connect GitHub first if you haven't done that yet.
3. Open **Styr** in the list and install it.
4. If setup does not open automatically, go to **Settings → Devices & Services → Add Integration → Styr**.
5. Enter the address Home Assistant uses to reach Styr, for example `https://styr.example.net`. Leave **API key** blank.
6. Open the link in Home Assistant. If you use a different address in your browser, open Styr there and enter the six-digit number under **Home Assistant**.
7. Compare the numbers. If they match, choose what to share and select **Erlauben** (allow) in Styr. Then continue in Home Assistant. The number expires after five minutes.

If your version of Styr does not support approval, update it or enter an API key in step 5. Create one with the `haushalt` scope under **Einstellungen → Kurzbefehle** in Styr.

On an older Home Assistant, from 2026.9 on, copy `custom_components/styr` into the folder `custom_components` of your configuration, restart Home Assistant, and continue with step 4.

## Choose what to share

With a current Styr server and integration, new connections start with counts, connection status and events without private details. In Styr, open **Einstellungen › Kurzbefehle › Freigaben ändern**. For the Home Assistant app, use the system key under **Integrationen**. Existing keys retain their rights until you choose **Zugriff einschränken**. Give other clients a separate key first.

You can share the shopping list, pantry and scans, meal plan and recipes (including photos and ingredient availability), and cooking steps and timers separately. Styr omits the names of people cooking. Writing to the list, booking stock and editing the plan each need a separate permission. Adding missing ingredients requires access to the plan and permission to edit the list. Undoing a booking that also changes the list requires both write permissions.

The integration provides 33 entities per household. You can track what expires today or has already expired, how many meals are planned, which ingredients are missing and how many timers are running. The plan covers today and six more days by default. Unshared areas appear unavailable. Check **Last successful update** and the live connection if data stops changing.

Assist understands nine questions in English and German. Try “What expires soon?”, “What can we cook now?” or “What is for dinner tomorrow at Holiday Home?”. With several households, give them distinct names and specify one in the question.

Home Assistant users with access to these entities can see the shared data. Today's meal title can appear in history. Detailed sensor attributes such as shopping items and recipes are excluded from recording. To include names, stations or cooking instructions in events, grant the corresponding access in Styr and enable **Store event details** in the integration options. Turning it off leaves earlier history intact.

If you need to reconnect or change the server address, leave the key field blank and compare the numbers again. Home Assistant checks that you are connecting to the same household.

## License

AGPL-3.0-or-later, like Styr itself. See [LICENSE](LICENSE).
