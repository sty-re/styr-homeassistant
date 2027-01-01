"""Config flow for the Styr integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import probatio as vol

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.hassio import HassioServiceInfo

from .api import (
    StyrApiClient,
    StyrApiError,
    StyrAuthError,
    StyrRedirectError,
    StyrScopeError,
)
from .const import (
    CONF_EXPIRING_SOON_DAYS,
    CONF_MEAL_PLAN_DAYS,
    CONF_POLLING_INTERVAL,
    DEFAULT_EXPIRING_SOON_DAYS,
    DEFAULT_MEAL_PLAN_DAYS,
    DEFAULT_POLLING_INTERVAL,
    DOMAIN,
    EXAMPLE_URL,
    MAX_EXPIRING_SOON_DAYS,
    MAX_MEAL_PLAN_DAYS,
    MAX_POLLING_INTERVAL,
    MIN_EXPIRING_SOON_DAYS,
    MIN_MEAL_PLAN_DAYS,
    MIN_POLLING_INTERVAL,
)
from .helpers import normalize_url
from .models import StyrInfo
from .pairing import Pairing, PairingError

_LOGGER = logging.getLogger(__name__)

URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): URL_SELECTOR,
        vol.Optional(CONF_API_KEY): API_KEY_SELECTOR,
    }
)

RECONFIGURE_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): URL_SELECTOR,
        vol.Required(CONF_API_KEY): API_KEY_SELECTOR,
    }
)

REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): API_KEY_SELECTOR,
    }
)

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(
            CONF_EXPIRING_SOON_DAYS,
            default=DEFAULT_EXPIRING_SOON_DAYS,
        ): NumberSelector(
            NumberSelectorConfig(
                min=MIN_EXPIRING_SOON_DAYS,
                max=MAX_EXPIRING_SOON_DAYS,
                step=1,
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(
            CONF_MEAL_PLAN_DAYS,
            default=DEFAULT_MEAL_PLAN_DAYS,
        ): NumberSelector(
            NumberSelectorConfig(
                min=MIN_MEAL_PLAN_DAYS,
                max=MAX_MEAL_PLAN_DAYS,
                step=1,
                mode=NumberSelectorMode.BOX,
            )
        ),
        vol.Required(
            CONF_POLLING_INTERVAL,
            default=DEFAULT_POLLING_INTERVAL,
        ): NumberSelector(
            NumberSelectorConfig(
                min=MIN_POLLING_INTERVAL,
                max=MAX_POLLING_INTERVAL,
                step=10,
                mode=NumberSelectorMode.BOX,
            )
        ),
    }
)


def _entry_title(info: StyrInfo) -> str:
    """Build a human-friendly config entry title."""
    if info.haushalt_name:
        return f"Styr ({info.haushalt_name})"
    return "Styr"


class StyrConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Styr."""

    VERSION = 1
    MINOR_VERSION = 1

    _pairing: Pairing

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._hassio_url: str | None = None
        self._hassio_api_key: str | None = None
        self._hassio_title: str = "Styr"

    async def _async_validate_connection(
        self, url: str, api_key: str
    ) -> tuple[StyrInfo | None, str | None]:
        """Validate URL and API key against GET /api/v1/info."""
        if not api_key:
            return None, "invalid_auth"
        client = StyrApiClient(url, api_key, async_get_clientsession(self.hass))
        try:
            info = await client.async_get_info()
        except StyrScopeError:
            return None, "insufficient_scope"
        except StyrAuthError:
            return None, "invalid_auth"
        except StyrRedirectError:
            # The form to sign in again has no field for the address
            return None, "redirected_reauth" if self.source == SOURCE_REAUTH else "redirected"
        except StyrApiError:
            return None, "cannot_connect"
        except Exception as err:
            # The exception text may contain credentials.
            _LOGGER.error(  # noqa: TRY400
                "Unexpected %s while connecting to Styr at %s", type(err).__name__, url
            )
            return None, "unknown"
        return info, None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Connect by address, optionally with an existing key."""
        if user_input is None:
            return self._show_user(None, {})
        url = normalize_url(user_input[CONF_URL])
        if url is None:
            return self._show_user(None, {CONF_URL: "invalid_url"})
        if api_key := user_input.get(CONF_API_KEY, "").strip():
            return await self._async_use_key(url, api_key)

        self._async_abort_entries_match({CONF_URL: url})
        try:
            self._pairing = await Pairing.async_start(async_get_clientsession(self.hass), url)
        except PairingError as err:
            return self._show_user(url, {"base": str(err)})
        return await self.async_step_pair()

    async def _async_use_key(self, url: str, api_key: str) -> ConfigFlowResult:
        """Check both manual and approved keys before continuing setup."""
        info, error = await self._async_validate_connection(url, api_key)
        if error is not None or info is None:
            return self._show_user(url, {"base": error or "unknown"})
        # A waiting discovery must not keep the user from adding Styr by hand
        await self.async_set_unique_id(info.instanz_id, raise_on_progress=False)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=_entry_title(info), data={CONF_URL: url, CONF_API_KEY: api_key}
        )

    def _show_user(self, url: str | None, errors: dict[str, str]) -> ConfigFlowResult:
        """Only suggest the validated address, never the key."""
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, {CONF_URL: url} if url else None
            ),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    async def async_step_pair(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wait for the user to confirm the same number in the app."""
        pairing = self._pairing
        errors: dict[str, str] = {}
        if user_input is not None:
            self._async_abort_entries_match({CONF_URL: pairing.url})
            try:
                api_key = await pairing.async_redeem(async_get_clientsession(self.hass))
            except PairingError as err:
                errors["base"] = str(err)
                if errors["base"] not in ("pair_pending", "pair_rate_limit", "cannot_connect"):
                    del self._pairing
                    return self._show_user(pairing.url, errors)
            else:
                del self._pairing
                return await self._async_use_key(pairing.url, api_key)

        return self.async_show_form(
            step_id="pair",
            errors=errors,
            description_placeholders={
                "user_code": pairing.user_code,
                "url": f"{pairing.url}/home-assistant?code={pairing.user_code}",
            },
        )

    async def async_step_hassio(self, discovery_info: HassioServiceInfo) -> ConfigFlowResult:
        """Handle discovery from the Styr Home Assistant app (Supervisor add-on)."""
        config = discovery_info.config
        raw_url = config.get("url")
        if isinstance(raw_url, str) and raw_url.strip():
            candidate_url = raw_url
        else:
            host = config.get("host")
            port = config.get("port")
            if not host or not port:
                return self.async_abort(reason="cannot_connect")
            scheme = "https" if config.get("ssl") else "http"
            candidate_url = f"{scheme}://{host}:{port}"

        normalized_url = normalize_url(candidate_url)
        if normalized_url is None:
            return self.async_abort(reason="cannot_connect")
        raw_key = config.get(CONF_API_KEY)
        if not isinstance(raw_key, str) or not (api_key := raw_key.strip()):
            return self.async_abort(reason="invalid_auth")

        info, error = await self._async_validate_connection(normalized_url, api_key)
        if error is not None or info is None:
            return self.async_abort(reason=error or "cannot_connect")
        # What the app said before is outdated, for example after a reinstallation
        flows = self.hass.config_entries.flow
        for flow in flows.async_progress_by_init_data_type(
            HassioServiceInfo, lambda other: other.slug == discovery_info.slug
        ):
            if flow["flow_id"] != self.flow_id:
                flows.async_abort(flow["flow_id"])

        entry = await self.async_set_unique_id(info.instanz_id)
        updates = {CONF_URL: normalized_url, CONF_API_KEY: api_key}
        # HA's discovery helper only reloads loaded entries and pending retries.
        if entry is not None and entry.state in (
            ConfigEntryState.SETUP_ERROR,
            ConfigEntryState.SETUP_IN_PROGRESS,
        ):
            return self.async_update_reload_and_abort(
                entry,
                data_updates=updates,
                reason="already_configured",
                reload_even_if_entry_is_unchanged=entry.state is ConfigEntryState.SETUP_ERROR,
            )
        self._abort_if_unique_id_configured(updates=updates)

        self._hassio_url = normalized_url
        self._hassio_api_key = api_key
        self._hassio_title = _entry_title(info)
        self.context["title_placeholders"] = {"name": self._hassio_title}
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding the discovered Styr Home Assistant app."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if self._hassio_url is None or self._hassio_api_key is None:
                return self.async_abort(reason="cannot_connect")
            # This may have waited for days, and the app may be gone or a new one by now
            info, error = await self._async_validate_connection(
                self._hassio_url, self._hassio_api_key
            )
            if info is not None:
                if info.instanz_id != self.unique_id:
                    return self.async_abort(reason="instance_changed")
                return self.async_create_entry(
                    title=_entry_title(info),
                    data={
                        CONF_URL: self._hassio_url,
                        CONF_API_KEY: self._hassio_api_key,
                    },
                )
            if error != "cannot_connect":
                return self.async_abort(reason=error or "unknown")
            # It may just be starting. The Supervisor does not announce it a second time
            errors["base"] = "app_cannot_connect"

        return self.async_show_form(
            step_id="hassio_confirm",
            errors=errors,
            last_step=True,
            description_placeholders={
                "name": self._hassio_title,
                "url": self._hassio_url or "",
            },
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """Initiate re-authentication when the API key is rejected or revoked."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle re-authentication confirmation with a new API key."""
        reauth_entry = self._get_reauth_entry()
        url = str(reauth_entry.data[CONF_URL])
        errors: dict[str, str] = {}

        if user_input is not None:
            api_key = str(user_input[CONF_API_KEY]).strip()
            info, error = await self._async_validate_connection(url, api_key)
            if error is not None or info is None:
                errors["base"] = error or "unknown"
            else:
                await self.async_set_unique_id(info.instanz_id, raise_on_progress=False)
                self._abort_if_unique_id_mismatch(reason="wrong_instance")
                return self.async_update_reload_and_abort(
                    reauth_entry,
                    data_updates={CONF_API_KEY: api_key},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"url": url},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of URL and API key."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            normalized_url = normalize_url(str(user_input[CONF_URL]))
            api_key = str(user_input[CONF_API_KEY]).strip()
            if normalized_url is None:
                errors[CONF_URL] = "invalid_url"
            else:
                info, error = await self._async_validate_connection(normalized_url, api_key)
                if error is not None or info is None:
                    errors["base"] = error or "unknown"
                else:
                    await self.async_set_unique_id(info.instanz_id, raise_on_progress=False)
                    self._abort_if_unique_id_mismatch(reason="wrong_instance")
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        title=_entry_title(info),
                        data_updates={
                            CONF_URL: normalized_url,
                            CONF_API_KEY: api_key,
                        },
                    )

        url = normalize_url((user_input or reconfigure_entry.data)[CONF_URL])
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                RECONFIGURE_SCHEMA, {CONF_URL: url} if url else None
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> StyrOptionsFlow:
        """Create the Styr options flow."""
        return StyrOptionsFlow()


class StyrOptionsFlow(OptionsFlowWithReload):
    """Handle Styr options with automatic entry reload on save."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage Styr integration options."""
        if user_input is not None:
            return self.async_create_entry(
                data={
                    CONF_EXPIRING_SOON_DAYS: int(user_input[CONF_EXPIRING_SOON_DAYS]),
                    CONF_MEAL_PLAN_DAYS: int(user_input[CONF_MEAL_PLAN_DAYS]),
                    CONF_POLLING_INTERVAL: int(user_input[CONF_POLLING_INTERVAL]),
                }
            )

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
