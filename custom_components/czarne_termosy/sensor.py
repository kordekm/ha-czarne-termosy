"""Sensory posiłków: dni tygodnia oraz dziś i jutro."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_BASE_URL, DOMAIN
from .coordinator import (
    CzarneTermosyConfigEntry,
    CzarneTermosyCoordinator,
    monday_of,
)
from .menu import Kid, Service, day_attributes, describe_day

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MealSensorDescription(SensorEntityDescription):
    """Opis sensora z dniem liczonym względem dzisiaj."""

    day_fn: Callable[[date], date]


def _weekday(key: str, offset: int) -> MealSensorDescription:
    return MealSensorDescription(
        key=key,
        translation_key=key,
        day_fn=lambda today: monday_of(today) + timedelta(days=offset),
    )


SENSORS = (
    MealSensorDescription(
        key="dzis",
        translation_key="dzis",
        day_fn=lambda today: today,
    ),
    MealSensorDescription(
        key="jutro",
        translation_key="jutro",
        day_fn=lambda today: today + timedelta(days=1),
    ),
    _weekday("poniedzialek", 0),
    _weekday("wtorek", 1),
    _weekday("sroda", 2),
    _weekday("czwartek", 3),
    _weekday("piatek", 4),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CzarneTermosyConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Dodaj sensory dzieci, także tych, które pojawią się później."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def add_new_kids() -> None:
        if not coordinator.last_update_success:
            return
        kids = coordinator.data.kids
        new = kids.keys() - known
        known.clear()
        known.update(kids)
        if new:
            async_add_entities(
                MealSensor(coordinator, kid, description)
                for kid_id, kid in kids.items()
                if kid_id in new
                for description in SENSORS
            )

    add_new_kids()
    entry.async_on_unload(coordinator.async_add_listener(add_new_kids))


class MealSensor(CoordinatorEntity[CzarneTermosyCoordinator], SensorEntity):
    """Co dziecko je danego dnia."""

    _attr_has_entity_name = True
    _unrecorded_attributes = frozenset({"posilki", "jadlospis"})
    entity_description: MealSensorDescription

    def __init__(
        self,
        coordinator: CzarneTermosyCoordinator,
        kid: Kid,
        description: MealSensorDescription,
    ) -> None:
        """Utwórz sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._kid_id = kid.id
        self._attr_unique_id = f"{kid.id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, kid.id)},
            name=kid.name,
            manufacturer="Czarne Termosy",
            model=kid.school,
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=coordinator.config_entry.data[CONF_BASE_URL],
        )

    @property
    def available(self) -> bool:
        """Sensor działa, jeśli pobrano jadłospis tego dziecka."""
        return super().available and self._kid_id in self.coordinator.data.menus

    @property
    def _day(self) -> date:
        return self.entity_description.day_fn(self.coordinator.data.today)

    @property
    def _services(self) -> tuple[Service, ...]:
        return self.coordinator.data.menus[self._kid_id].get(self._day, ())

    @property
    def native_value(self) -> str:
        """Zamówione posiłki albo powód ich braku."""
        return describe_day(self._services)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Szczegóły dnia i pełny jadłospis szkoły."""
        return day_attributes(self._day, self._services)
