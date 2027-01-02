# Changelog

## 0.3.10

- If you cancel while Styr is still saving a scanned code, you can fill in the next one right away. The fields used to stay locked for up to 15 seconds.
- If a new name already exists and you cancel, Styr asks before discarding what you typed.
- A double tap no longer hits a button in the first sheet you open after loading a page.

## 0.3.9

**If you limited what Home Assistant may read or change in Styr since 0.3.7**, set it again under **Einstellungen › Siri und Kurzbefehle**. Styr didn't save your choice, so the key kept its previous permissions.

- Sheets follow your finger and ask before discarding what you entered.
- Names and amounts stay readable at the largest text size.
- Main buttons stay bold in dark mode and turn grey while waiting. ⌘F and Ctrl+F jump to search.
- VoiceOver announces changes and scans once.
- Styr repairs names from Home Assistant whose special characters were saved incorrectly.

## 0.3.7

New connections start with daily counts. Under **Einstellungen › Kurzbefehle** in Styr, choose what to share from the shopping list, pantry, meal plan, recipes and cooking sessions. Allow changes separately. Existing keys keep their permissions.

- Check what expires today, what has already expired, missing ingredients, cookable recipes and active timers. Ask Assist nine questions in English or German.
- To reconnect or change the address, leave the key field blank and confirm the number in Styr.
- **If your automations use names or amounts in events**, grant read access in Styr and enable **Store event details** in Home Assistant. Event details are off by default. Previous history remains available.

## 0.3.6

- If you run Styr 0.3.6 or later in Docker, enter its address in Home Assistant and leave the API key blank. Open the link, compare the six-digit number in both apps and approve the connection in Styr. Confirm in Home Assistant within five minutes.

## 0.3.5

- If Pleje or Kvit was still starting when you opened **Einstellungen › Verbindungen**, reopen it once both apps are running. Styr looks again right away instead of waiting a minute.
- Styr now explains how Kvit 0.8.9 or later reads receipt items and quantities from Paperless text without AI.

## 0.3.4

Styr and [Kvit](https://github.com/bryggers/kvit-homeassistant) now find each other on the same Home Assistant. In Styr, open **Einstellungen › Verbindungen**, then choose **Verbinden** next to Kvit. Compare the numbers and select **Erlauben** in Kvit only if they match.

- Sign in to Kvit with a personal Paperless superuser account. The service account can stay read-only.
- Styr issues a key limited to receipts. You can leave the Styr port closed.
- Without a fixed Kvit address, **Kvit in Home Assistant** takes Home Assistant administrators to the Kvit app page.

Kvit 0.8.6 for Home Assistant has no setting for the image model needed to identify items on new receipts. Pairing works independently of this setting.

## 0.3.3

- No other page can embed Styr anymore. The app in the sidebar is not affected. If you also show Styr on a dashboard as a webpage, that card stays empty.
- Signing in with OIDC works with Authelia without extra settings on the client. If you fill in the allowed groups, Styr now asks for them. With Authelia and Pocket ID you had to add `groups` to the scopes before.
- Behind a reverse proxy, 20 wrong passwords from anywhere locked the sign-in for everyone. With `origin` on https, Styr now counts per device. Your proxy has to send `X-Forwarded-For`.
- A new password also stops the notifications on all other devices. Before, they kept arriving there.
- If you removed someone while one of their requests was still running, they could invite themselves back. That no longer works.
- Without signing in, Styr accepts at most 100 kB. If it can be reached from the internet, large requests could make it crash before.
- With `log_level: trace`, passwords and keys no longer end up in the log.
- The [full list](https://github.com/sty-re/styr/blob/main/docs/aenderungsverlauf.md) is in German.

There is nothing to set up. The integration has not changed. You don't have to restart Home Assistant for it.

## 0.3.2

- If you fill in only half of the options for OIDC, recipe reading or speech, Styr starts without that part and says in the log what is missing. With half of OIDC, the sidebar works and signing in with a password stays off. Before, the whole app stayed down, and the sidebar only showed "502: Bad Gateway".
- Web Push names `https://sty.re` as the contact instead of your `origin`. Apple refuses every message if that name only exists at home, for example `https://nas.local:3000`.
- An automation that starts with a binary sensor now finds the matching values in the other sensors. Before, it saw the ones from a moment earlier.
- If Styr does not answer while you add something to the shopping list, Home Assistant says just that. Before, it showed a line about sockets. The repair for an unreachable Styr now says where to change its address.
- The app needs Home Assistant 2026.9 or newer. The integration never loaded on an older one, but nothing said so.
- At the direct address, you stay signed in for 90 days without opening Styr. Before, it could end after 45.
- After a power failure on a slow SD card, Styr waits up to ten minutes for its database. Before, it gave up after one minute and stayed off.
- If you get a Docker server later, the documentation shows how to move what is in Styr there. Options and notifications are set up again.

## 0.3.1

Updates Styr from 0.2.0 to 0.3.1. There is nothing to set up. The first start changes the database, so have Home Assistant create a backup when you update. Going back to 0.2.0.1 needs that backup. Restart Home Assistant once afterward to load the new version of the integration.

- Styr finds Pleje when both run as apps: Compare a number on both sides and allow it, no key to copy. This needs Pleje 0.5.0 or newer. The settings ask Pleje whether it still knows Styr, and say so when the connection works in only one direction.
- With [Kvit](https://github.com/bryggers/kvit), which reads receipts from Paperless-ngx, a grocery receipt fills the pantry and checks off what was on the shopping list. Kvit runs with Docker and needs direct access to Styr.
- Lists, cards and switches have new sizes, like the current iOS.
- Names with umlauts arrive intact. "Jörg" used to become "JÃ¶rg". The display name of an existing account is corrected the next time that person opens Styr in the sidebar.
- With `origin` on https and Home Assistant opened over http, signing in to the sidebar with a Styr account started over again and again. Now it works.
- The first account is only created in the sidebar. Before, anyone who could reach the open port could create it.
- For `origin`, you can paste the address of a page, and for `vapid_subject`, a plain email address is enough. If the app cannot use one of the two values, it ignores it, starts anyway, and says so in the log.
- If the discovered app does not answer yet when you confirm it, it stays listed, and you can try again. If the app gets a new key, the integration uses it right away, even when loading had failed with the old one. If you remove the app and install it again, Styr is discovered as a new one: Add it and delete the old entry.
- "Visit" on the device leads to Styr in Home Assistant instead of an address that only works inside it.
- The [full list](https://github.com/sty-re/styr/blob/main/docs/aenderungsverlauf.md) is in German.

## 0.2.0.1

- Adds options for what Styr 0.2.0 can do but the app could not turn on: reading recipes from photos and text, speaking instead of typing, scan stations and kitchen scales. All of them are off unless you set them up.

## 0.2.0

- Updates Styr to 0.2.0. It can be connected with Pleje, an app for the maintenance of house and devices: enter it in one of the two, and both know each other.
- Fixes dates. The app was missing all languages except English, so the morning notification did not find the meal of the day, "Bald wieder dran" stayed empty, and some weekdays were in English.
- Leaves the database alone if a backup broke off and left its copy behind. Before, the next start loaded that outdated copy. After a restore, the replaced database is kept until the app has started once more.
- Restricts the app to `custom_components/styr` inside the Home Assistant configuration directory.

## 0.1.0

- Initial release of the Styr Home Assistant App.
- Runs Styr together with an embedded PostgreSQL 18 database managed by s6-overlay v3.
- Enables Home Assistant Ingress with a sidebar panel (`Styr`) and automatic user sign-in.
- Adds optional direct port (`3000/tcp`) and configuration options for `ORIGIN`, OIDC, local accounts, Open Food Facts, household name, and Ingress registration mode.
- Adds Supervisor discovery for the `styr` custom integration with automatic `haushalt`-scoped API key creation and revocation recovery.
- Adds optional automatic installation and updates of `custom_components/styr` into `/config/custom_components/styr`.
- Adds consistent PostgreSQL hot backup hooks (`backup_pre`/`backup_post`) with automatic restore on startup.
- Includes a dedicated AppArmor profile and Docker `HEALTHCHECK`.
