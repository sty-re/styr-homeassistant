"""Config flow for the Styr integration."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any
from urllib.parse import urlparse

import probatio as vol

from homeassistant.config_entries import (
    ConfigEntry,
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
    StyrAuthError,
    StyrConnectionError,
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
    MAX_EXPIRING_SOON_DAYS,
    MAX_MEAL_PLAN_DAYS,
    MAX_POLLING_INTERVAL,
    MIN_EXPIRING_SOON_DAYS,
    MIN_MEAL_PLAN_DAYS,
    MIN_POLLING_INTERVAL,
)
from .models import StyrInfo

_LOGGER = logging.getLogger(__name__)

URL_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.URL))
API_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

USER_SCHEMA = vol.Schema(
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


def _normalize_url(raw_url: str) -> str | None:
    """Validate and normalize a Styr base URL."""
    cleaned = raw_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return cleaned


def _entry_title(info: StyrInfo) -> str:
    """Build a human-friendly config entry title."""
    if info.haushalt_name:
        return f"Styr ({info.haushalt_name})"
    return "Styr"


class StyrConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Styr."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._hassio_url: str | None = None
        self._hassio_api_key: str | None = None
        self._hassio_title: str = "Styr"

    async def _async_validate_connection(
        self, url: str, api_key: str
    ) -> tuple[StyrInfo | None, str | None]:
        """Validate URL and API key against GET /api/v1/info."""
        client = StyrApiClient(url, api_key, async_get_clientsession(self.hass))
        try:
            info = await client.async_get_info()
        except StyrScopeError:
            return None, "insufficient_scope"
        except StyrAuthError:
            return None, "invalid_auth"
        except StyrConnectionError:
            return None, "cannot_connect"
        except Exception:
            _LOGGER.exception("Unexpected error while connecting to Styr at %s", url)
            return None, "unknown"
        return info, None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle manual configuration by URL and API key."""
        errors: dict[str, str] = {}

        if user_input is not None:
            normalized_url = _normalize_url(str(user_input[CONF_URL]))
            api_key = str(user_input[CONF_API_KEY]).strip()
            if normalized_url is None:
                errors[CONF_URL] = "invalid_url"
            else:
                info, error = await self._async_validate_connection(normalized_url, api_key)
                if error is not None or info is None:
                    errors["base"] = error or "unknown"
                else:
                    await self.async_set_unique_id(info.instanz_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=_entry_title(info),
                        data={
                            CONF_URL: normalized_url,
                            CONF_API_KEY: api_key,
                        },
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_hassio(
        self, discovery_info: HassioServiceInfo
    ) -> ConfigFlowResult:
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

        normalized_url = _normalize_url(candidate_url)
        api_key = str(config.get("api_key", "")).strip()
        if normalized_url is None or not api_key:
            return self.async_abort(reason="invalid_auth")

        info, error = await self._async_validate_connection(normalized_url, api_key)
        if error is not None or info is None:
            return self.async_abort(reason=error or "cannot_connect")

        await self.async_set_unique_id(info.instanz_id)
        self._abort_if_unique_id_configured(
            updates={
                CONF_URL: normalized_url,
                CONF_API_KEY: api_key,
            }
        )

        self._hassio_url = normalized_url
        self._hassio_api_key = api_key
        self._hassio_title = _entry_title(info)
        self.context["title_placeholders"] = {"name": self._hassio_title}
        return await self.async_step_hassio_confirm()

    async def async_step_hassio_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding the discovered Styr Home Assistant app."""
        if user_input is not None:
            if self._hassio_url is None or self._hassio_api_key is None:
                return self.async_abort(reason="cannot_connect")
            return self.async_create_entry(
                title=self._hassio_title,
                data={
                    CONF_URL: self._hassio_url,
                    CONF_API_KEY: self._hassio_api_key,
                },
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="hassio_confirm",
            description_placeholders={
                "name": self._hassio_title,
                "url": self._hassio_url or "",
            },
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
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
                await self.async_set_unique_id(info.instanz_id)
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
            normalized_url = _normalize_url(str(user_input[CONF_URL]))
            api_key = str(user_input[CONF_API_KEY]).strip()
            if normalized_url is None:
                errors[CONF_URL] = "invalid_url"
            else:
                info, error = await self._async_validate_connection(normalized_url, api_key)
                if error is not None or info is None:
                    errors["base"] = error or "unknown"
                else:
                    await self.async_set_unique_id(info.instanz_id)
                    self._abort_if_unique_id_mismatch(reason="wrong_instance")
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        title=_entry_title(info),
                        data_updates={
                            CONF_URL: normalized_url,
                            CONF_API_KEY: api_key,
                        },
                    )

        suggested = user_input or {CONF_URL: reconfigure_entry.data[CONF_URL]}
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, suggested),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> StyrOptionsFlow:
        """Create the Styr options flow."""
        return StyrOptionsFlow()


class StyrOptionsFlow(OptionsFlowWithReload):
    """Handle Styr options with automatic entry reload on save."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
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
