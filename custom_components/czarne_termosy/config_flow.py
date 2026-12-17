"""Konfiguracja integracji w interfejsie HA."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from aiohttp import CookieJar
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from yarl import URL

from .api import (
    CzarneTermosyAuthError,
    CzarneTermosyClient,
    CzarneTermosyError,
    CzarneTermosyRateLimitError,
)
from .const import CONF_BASE_URL, DEFAULT_BASE_URL, DOMAIN

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(
    TextSelectorConfig(type=TextSelectorType.PASSWORD, autocomplete="current-password")
)
USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.EMAIL, autocomplete="email")
        ),
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
        vol.Required(CONF_BASE_URL, default=DEFAULT_BASE_URL): TextSelector(
            TextSelectorConfig(type=TextSelectorType.URL)
        ),
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR})


def normalize_base_url(value: str) -> str | None:
    """Zwróć sam adres serwera albo None, gdy to nie jest adres HTTPS."""
    try:
        url = URL(value.strip())
        if url.scheme != "https" or not url.host:
            return None
        return str(url.origin())
    except ValueError:
        return None


class CzarneTermosyConfigFlow(ConfigFlow, domain=DOMAIN):
    """Dodawanie konta rodzica."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zapytaj o dane logowania."""
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = normalize_base_url(user_input[CONF_BASE_URL])
            if base_url is None:
                errors[CONF_BASE_URL] = "invalid_url"
            else:
                data = {
                    CONF_EMAIL: user_input[CONF_EMAIL].strip(),
                    CONF_PASSWORD: user_input[CONF_PASSWORD],
                    CONF_BASE_URL: base_url,
                }
                user_id = await self._async_sign_in(data, errors)
                if user_id:
                    await self.async_set_unique_id(user_id)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(title=data[CONF_EMAIL], data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Serwis odrzucił zapisane hasło."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Zapytaj o nowe hasło."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            user_id = await self._async_sign_in({**entry.data, **user_input}, errors)
            if user_id:
                await self.async_set_unique_id(user_id)
                self._abort_if_unique_id_mismatch()
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={CONF_EMAIL: entry.data[CONF_EMAIL]},
            errors=errors,
        )

    async def _async_sign_in(
        self, data: Mapping[str, Any], errors: dict[str, str]
    ) -> str | None:
        client = CzarneTermosyClient(
            async_create_clientsession(self.hass, cookie_jar=CookieJar()),
            data[CONF_BASE_URL],
            data[CONF_EMAIL],
            data[CONF_PASSWORD],
        )
        try:
            return await client.async_sign_in()
        except CzarneTermosyAuthError:
            errors["base"] = "invalid_auth"
        except CzarneTermosyRateLimitError:
            errors["base"] = "rate_limited"
        except CzarneTermosyError as err:
            _LOGGER.debug("Logowanie nie powiodło się: %s", err)
            errors["base"] = "cannot_connect"
        return None
