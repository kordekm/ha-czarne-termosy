"""Integracja Czarne Termosy: posiłki dzieci z serwisu Czarne Termosy."""

from __future__ import annotations

from datetime import datetime
from random import randint

from aiohttp import CookieJar
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import CzarneTermosyClient
from .const import CONF_BASE_URL, DOMAIN
from .coordinator import CzarneTermosyConfigEntry, CzarneTermosyCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(
    hass: HomeAssistant, entry: CzarneTermosyConfigEntry
) -> bool:
    """Uruchom integrację dla jednego konta rodzica."""
    client = CzarneTermosyClient(
        async_create_clientsession(hass, cookie_jar=CookieJar()),
        entry.data[CONF_BASE_URL],
        entry.data[CONF_EMAIL],
        entry.data[CONF_PASSWORD],
    )
    coordinator = CzarneTermosyCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def remove_stale_devices() -> None:
        """Usuń urządzenia dzieci, których nie ma już na koncie."""
        if not coordinator.last_update_success:
            return
        registry = dr.async_get(hass)
        current = {(DOMAIN, kid_id) for kid_id in coordinator.data.kids}
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            if not device.identifiers & current:
                registry.async_remove_device(device.id)

    remove_stale_devices()
    entry.async_on_unload(coordinator.async_add_listener(remove_stale_devices))

    async def refresh_after_midnight(_now: datetime) -> None:
        await coordinator.async_refresh()

    # Losowa sekunda, by instalacje nie pytały serwisu jednocześnie.
    entry.async_on_unload(
        async_track_time_change(
            hass, refresh_after_midnight, hour=0, minute=0, second=randint(5, 59)
        )
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: CzarneTermosyConfigEntry
) -> bool:
    """Wyłącz integrację."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
