"""Pobieranie jadłospisów dzieci."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    CzarneTermosyAuthError,
    CzarneTermosyClient,
    CzarneTermosyError,
    CzarneTermosyRateLimitError,
)
from .const import DOMAIN, UPDATE_INTERVAL
from .menu import Kid, Menu

_LOGGER = logging.getLogger(__name__)

type CzarneTermosyConfigEntry = ConfigEntry[CzarneTermosyCoordinator]


@dataclass(frozen=True, slots=True)
class CzarneTermosyData:
    """Wynik jednego odświeżenia."""

    today: date
    kids: dict[str, Kid]
    # Brak klucza oznacza, że jadłospisu tego dziecka nie udało się pobrać.
    menus: dict[str, Menu]


class CzarneTermosyCoordinator(DataUpdateCoordinator[CzarneTermosyData]):
    """Odświeża dzieci i ich jadłospisy."""

    config_entry: CzarneTermosyConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: CzarneTermosyConfigEntry,
        client: CzarneTermosyClient,
    ) -> None:
        """Utwórz koordynator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client

    async def _async_update_data(self) -> CzarneTermosyData:
        today = dt_util.now().date()
        # W niedzielę „jutro” należy już do następnego tygodnia.
        weeks = sorted({monday_of(today), monday_of(today + timedelta(days=1))})
        menus: dict[str, Menu] = {}
        last_error: CzarneTermosyError | None = None
        try:
            kids = {kid.id: kid for kid in await self.client.async_get_kids()}
            for kid_id in kids:
                try:
                    menu: Menu = {}
                    for week in weeks:
                        menu |= await self.client.async_get_week(kid_id, week)
                except CzarneTermosyAuthError, CzarneTermosyRateLimitError:
                    raise
                except CzarneTermosyError as err:
                    _LOGGER.warning("Nie udało się pobrać jadłospisu dziecka: %s", err)
                    last_error = err
                else:
                    menus[kid_id] = menu
        except CzarneTermosyAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except CzarneTermosyRateLimitError as err:
            raise UpdateFailed(str(err), retry_after=err.retry_after) from err
        except CzarneTermosyError as err:
            raise UpdateFailed(str(err)) from err
        if last_error and not menus:
            raise UpdateFailed(str(last_error)) from last_error
        return CzarneTermosyData(today=today, kids=kids, menus=menus)


def monday_of(day: date) -> date:
    """Poniedziałek tygodnia zawierającego podany dzień."""
    return day - timedelta(days=day.weekday())
