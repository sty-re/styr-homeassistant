# Changelog

## 0.1.0

- Initial release of the Styr Home Assistant App.
- Runs Styr together with an embedded PostgreSQL 18 database managed by s6-overlay v3.
- Enables Home Assistant Ingress with a sidebar panel (`Styr`) and automatic user sign-in.
- Adds optional direct port (`3000/tcp`) and configuration options for `ORIGIN`, OIDC, local accounts, Open Food Facts, household name, and Ingress registration mode.
- Adds Supervisor discovery for the `styr` custom integration with automatic `haushalt`-scoped API key creation and revocation recovery.
- Adds optional automatic installation and updates of `custom_components/styr` into `/config/custom_components/styr`.
- Adds consistent PostgreSQL hot backup hooks (`backup_pre`/`backup_post`) with automatic restore on startup.
- Includes a dedicated AppArmor profile and Docker `HEALTHCHECK`.
