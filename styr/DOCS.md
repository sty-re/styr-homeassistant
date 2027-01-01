# Styr — Home Assistant App

**Styr** is a self-hosted household web app for managing your shopping list, pantry inventory, meal plan, and recipes. This Home Assistant app runs Styr together with its own managed PostgreSQL 18 database inside a single container.

## Getting Started

1. Install the **Styr** app, turn on **Show in sidebar**, and start it.
2. On first start, the app automatically:
   - Generates a random PostgreSQL password and Web Push VAPID keys in `/data/secrets/`.
   - Initializes PostgreSQL 18 under `/data/postgres` and applies all Styr database migrations.
   - Generates a scoped (`haushalt`) API key for Home Assistant and publishes a Supervisor discovery message.
   - Copies the bundled `styr` custom integration into `/config/custom_components/styr` (when `install_integration` is enabled).
3. Click **Open Web UI** (or **Styr** in the Home Assistant sidebar). Home Assistant Ingress signs you in automatically using your Home Assistant user account.
4. **First-time integration setup:** If `install_integration` is enabled (the default), **restart Home Assistant once** after the app starts for the first time so Home Assistant loads `/config/custom_components/styr`. Afterward, open **Settings → Devices & Services** and confirm the auto-discovered **Styr** integration with one click.
5. **After an update of the app,** restart Home Assistant once if the log says that the integration was updated. Until then, Home Assistant keeps using the old one.

> **Using the Marketplace instead?** If you prefer to manage the `styr` integration through the Marketplace, disable `install_integration` in the app configuration before starting (or anytime afterward).

## Home Assistant permissions

The app creates a system key on first start. With a current Styr server, this key shares daily counts and events without item names. In Styr, open **Einstellungen › Kurzbefehle › Integrationen (Systemschlüssel)** and choose **Freigaben ändern**. Select the shopping list, pantry and scans, meals and recipes, or cooking steps and timers. Enable changes separately for the list, pantry and meal plan. Unshared areas appear unavailable in Home Assistant.

Existing keys keep their permissions after an update. Use **Zugriff einschränken** to restrict an older household key. For names or quantities in events, also enable **Store event details** in the integration options. Already recorded events stay in history. If you connect Styr running in Docker, choose the same permissions when confirming the six-digit number in Styr.

## Pair with Kvit

Install [Kvit](https://github.com/bryggers/kvit-homeassistant) on the same Home Assistant and connect it to Paperless. Pairing works without the Styr integration or a host port for Styr.

1. Open Kvit and sign in with your personal Paperless superuser account. Leave its service account on read-only access.
2. Open Styr from the sidebar. Under **Einstellungen › Verbindungen**, choose **Verbinden** next to **Kvit**.
3. Compare the two numbers. If they match, select **Erlauben** in Kvit. Styr gives Kvit a key limited to receipts. You can revoke it with **Verbindung trennen**.

If Kvit or Pleje is missing, reopen **Einstellungen › Verbindungen** once both apps are running.

After pairing, **Kvit in Home Assistant** opens the Kvit app page for Home Assistant administrators. Choose **Open Web UI** and then **Kvit öffnen**. You can also use Kvit's own address, normally on port 3400 on your local network. If Kvit provides a fixed address, **Kvit öffnen** in Styr takes you there directly.

Kvit 0.8.9 or later can read items and quantities from Paperless text without AI. In Home Assistant, open **Einstellungen › Apps › Kvit › Konfiguration** and select **Paperless** under **Kassenbons automatisch erkennen**. An update keeps your previous choice, including **Aus**.

## Direct Access (iPhone Home-Screen App & Web Push)

By default, Styr is only reachable through Home Assistant Ingress and exposes no host port. This is enough for desktop browsers and quick access inside the Home Assistant Companion App.

However, **enabling direct access is worth it** if you want:

- **The iPhone / iPad home-screen PWA:** iOS only allows installing Styr via Safari's **Add to Home Screen** when Styr is served at its own origin (not inside Home Assistant's Ingress iframe).
- **Web Push notifications:** Morning meal reminders and cooking timer alerts require a standalone HTTPS origin (and on iOS, an installed home-screen PWA).
- **Dedicated barcode scan stations** (`/vorrat/station`), **kitchen scales** or **Apple Shortcuts / Siri** calling `/api/liste` directly.

### How to enable direct access

1. In the app's **Configuration → Network** section, turn on **Show disabled ports** and assign a host port to `3000/tcp` (for example `3000`).
2. Place an **HTTPS reverse proxy** (such as Caddy, Nginx Proxy Manager, Traefik, or Tailscale Serve) in front of `http://<home-assistant-ip>:3000`.
3. Ensure your reverse proxy forwards `X-Forwarded-Proto: https`, `X-Forwarded-Host: <your-domain>` and `X-Forwarded-For`. The last one tells Styr who is guessing passwords. Without it, one stranger could lock out everyone.
   - Under **Options**, turn on **Show unused optional configuration options** and set **Public origin URL (optional)** (`origin`, e.g. `https://styr.example.com`) so invite links created inside Ingress point to your direct URL. Styr validates Ingress CSRF against the forwarded Supervisor host, so both Ingress and direct HTTPS access work side by side even with a fixed `origin`.
4. For signing in outside Ingress (on the iPhone home-screen app), either keep `local_accounts` enabled (`auto` or `on`) or configure OIDC (`oidc_issuer` and `oidc_client_id`).
   - Your account from the sidebar has no password and does not work there. Once `origin` is set, invite yourself under **Einstellungen › Personen** and open the link to create a second account with a password. OIDC creates a second account as well. Notifications and personal settings belong to the account you are signed in with.

For Pleje running outside Home Assistant, choose a host port that is free
on the Home Assistant machine. For example, use port `3000` for Styr and
`3100` for Pleje if both apps need direct access. Set Styr's `origin` to an
address Pleje can reach, preferably over HTTPS. On a trusted LAN this could
also be `http://192.168.1.20:3000`. Keep the port off the public internet.
Check that Styr can reach Pleje as well, then retry the connection.

For `origin`, only the scheme (`http` or `https`), host and port count.
Anything after them is ignored, so you can paste the address from your
browser. A sidebar URL does not work, because it belongs to Home Assistant.
With a wrong address, direct access and invitation links do not work. The app
ignores an address it cannot use, such as a sidebar URL, and says so in the log.

Home Assistant discovery always uses the internal host and port `3000`.
If discovery fails, the server stays available and the log says so. Check the
Supervisor and restart the app to try again.

If you changed something in `/config/custom_components/styr`, back it up and
turn off `install_integration` before you start the app. It replaces an older
version of the integration, including your changes. A directory it cannot
identify stays as it is. If the Marketplace manages the integration, turn off
`install_integration` as well.

## Configuration Options

Home Assistant hides most options without a value until you turn on **Show unused optional configuration options**.

| Option | Default | Description |
| --- | --- | --- |
| `household_name` | `""` | Optional household name exposed via `/api/v1/info` (`HAUSHALT_NAME`). |
| `ha_ingress_registration` | `invited` | `invited` (`HA_INGRESS_ANMELDUNG=eingeladen`) automatically creates only the first Styr account on first Ingress open. Everyone else needs a separate Styr account, created from an invitation link at the direct address. They sign in with it there, and also in the sidebar if the account has a password; `all` (`alle`) auto-creates a Styr account for every Home Assistant user opening Ingress. |
| `local_accounts` | `auto` | `auto` lets Styr enable local accounts unless OIDC is configured; `on` / `off` force `LOKALE_KONTEN=an` / `aus`. |
| `origin` | *(unset)* | Optional public `ORIGIN` URL (e.g. `https://styr.example.com`). Used for direct access and shareable invite links; works alongside Home Assistant Ingress. |
| `vapid_subject` | *(unset)* | Optional `VAPID_SUBJECT` contact (e.g. `mailto:admin@example.com`). Defaults to `https://sty.re`. |
| `open_food_facts` | `false` | Enables barcode lookup on Open Food Facts (`OPEN_FOOD_FACTS=an`). |
| `open_food_facts_contact` | *(unset)* | Optional contact string sent to Open Food Facts (`OFF_KONTAKT`). |
| `scan_stations` | `false` | Turns on [scan stations](https://docs.sty.re/scanstation/) (`STATIONEN=an`). They need direct access. |
| `kitchen_scales` | `false` | Turns on [kitchen scales](https://docs.sty.re/waage/) (`WAAGEN=an`). They need direct access. |
| `ai_provider` | `off` | Who [reads recipes](https://docs.sty.re/rezepte-lesen-lassen/) from photos and text (`KI_ANBIETER`): `claude`, `openai`, or `compatible` for your own server. The photos and texts are sent there. |
| `ai_api_key` | *(unset)* | Your key at the provider (`KI_SCHLUESSEL`). Required for `claude` and `openai`. |
| `ai_model` | *(unset)* | Model that reads (`KI_MODELL`). It has to understand images. |
| `ai_url` | *(unset)* | Address of your own server, e.g. `http://192.168.1.20:11434/v1` (`KI_ADRESSE`). Required for `compatible`, ignored otherwise. |
| `speech_url` | *(unset)* | Server that writes down speech (`KI_SPRACHE_ADRESSE`): `https://api.openai.com/v1` or your own Whisper server. Unset means no microphone. |
| `speech_api_key` | *(unset)* | Key for that server (`KI_SPRACHE_SCHLUESSEL`). With OpenAI, `ai_api_key` is used if `ai_provider` is `openai`. |
| `speech_model` | *(unset)* | Model that writes down speech (`KI_SPRACHE_MODELL`). |
| `oidc_issuer` | *(unset)* | OpenID Connect provider issuer URL (`OIDC_ISSUER`). |
| `oidc_client_id` | *(unset)* | OpenID Connect client ID (`OIDC_CLIENT_ID`). |
| `oidc_client_secret` | *(unset)* | Optional OpenID Connect client secret (`OIDC_CLIENT_SECRET`); omit for public PKCE clients. |
| `oidc_name` | *(unset)* | Label for the SSO button (`OIDC_NAME`, default `SSO`). |
| `oidc_scopes` | *(unset)* | Space-separated OIDC scopes (`OIDC_SCOPES`, must contain `openid`). |
| `oidc_registration` | *(unset)* | `invited` (`eingeladen`) or `all` (`alle`) for `OIDC_ANMELDUNG`. |
| `oidc_groups` | *(unset)* | Comma-separated allowed OIDC groups (`OIDC_GRUPPEN`). |
| `oidc_emails` | *(unset)* | Comma-separated allowed OIDC emails or `@domain` entries (`OIDC_EMAILS`). |
| `install_integration` | `true` | Copies bundled `custom_components/styr` into `/config/custom_components/styr` when missing or older. |
| `log_level` | `info` | Verbosity of app logs (`trace`, `debug`, `info`, `notice`, `warning`, `error`, `fatal`). |

The microphone and the live camera only work when Home Assistant or your direct address is opened over HTTPS. That is a rule of the browsers.

## Pleje

[Pleje](https://github.com/bryggers/pleje) looks after the maintenance of house and devices. Connect it under **Einstellungen › Verbindungen** in Styr, or enter Styr in Pleje; once is enough. Styr then shows on its start page what is due, and Pleje knows which batteries are in stock and puts missing ones on the shopping list. If both run as apps in Home Assistant, Styr lists Pleje there under **Gefunden**. Tap **Verbinden** and remember the number, then open Pleje and tap **Erlauben** if it shows the same one. This needs Pleje 0.5.0 or newer. Setting up the Pleje integration offers to connect them as well.

## Backups and Restore

This app uses Home Assistant's **hot backup** lifecycle (`backup_pre` and `backup_post`) to guarantee a transactionally consistent PostgreSQL 18 backup without stopping Styr:

1. Before Home Assistant archives `/data`, `styr-backup-pre` runs `pg_dump --format=custom` into `/data/backup/styr.dump` (including all recipe and product images stored in PostgreSQL).
2. Home Assistant backs up `/data` (including `/data/backup/styr.dump` and `/data/secrets/`).
3. After archiving completes, `styr-backup-post` removes `/data/backup/styr.dump` to reclaim disk space.
4. On **restore**, if `/data/backup/styr.dump` is present in `/data`, the app initializes a fresh PostgreSQL 18 cluster, restores the dump atomically via `pg_restore --single-transaction`, removes the dump file, and runs any pending migrations. The cluster it replaces is kept in `/data/postgres.pre-restore` until the app has started once more. If a backup was created while the app was stopped, PostgreSQL starts directly from the cleanly shut-down `/data/postgres` cluster.
5. If a backup breaks off before step 3, the dump stays behind. On the next start, the app sees that the database is newer, leaves it alone, and renames the dump to `styr.dump.unused`.

If you get a Docker server later, a Home Assistant backup is enough to [move Styr there](https://docs.sty.re/home-assistant/#von-der-app-nach-docker-umziehen) (in German). There is no way back into the app.

## Permissions and Security

- **Minimal Supervisor access:** Neither `hassio_api` nor `homeassistant_api` is requested. The app only uses the built-in Supervisor self-info and discovery endpoints permitted for its `styr` discovery service.
- **Home Assistant config mapping (`homeassistant_config`, read-write):** Requested solely so the optional `install_integration` feature can place `custom_components/styr` into `/config/custom_components/styr`. Nothing else in `/config` is read or modified.
- **AppArmor:** Ships with a dedicated AppArmor profile (`apparmor.txt`) confining PostgreSQL, Node.js, and s6-overlay to required paths and capabilities.
- **Discovery API key rotation:** The integration API key is persisted in `/data/secrets/discovery_api_key`. If it is ever revoked in Styr, restarting the app automatically generates a replacement key and re-publishes discovery so Home Assistant updates the integration transparently.
