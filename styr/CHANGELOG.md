# Changelog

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
