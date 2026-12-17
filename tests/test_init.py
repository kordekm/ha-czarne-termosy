"""Testy działania integracji w Home Assistancie."""

from datetime import UTC, datetime, timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.czarne_termosy.const import DOMAIN, UPDATE_INTERVAL

from .conftest import FakeService, kid, service


async def _setup(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    local_day: str,
) -> None:
    """Uruchom integrację w południe podanego dnia."""
    await hass.config.async_set_time_zone("Europe/Warsaw")
    freezer.move_to(f"{local_day}T11:00:00+00:00")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Przesuń czas do następnego odświeżenia."""
    freezer.tick(UPDATE_INTERVAL + timedelta(seconds=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, kid_id: str, key: str) -> str | None:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{kid_id}_{key}"
    )
    state = hass.states.get(entity_id) if entity_id else None
    return state.state if state else None


def _opis(hass: HomeAssistant, kid_id: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{kid_id}_{key}"
    )
    return hass.states.get(entity_id).attributes["opis"]


async def test_seven_sensors_per_kid(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Każde dziecko ma własne urządzenie i własne posiłki."""
    fake.days = {
        "k1": {
            "2026-12-16": [service("lunch", "ordered", "Zupa", "Ryba")],
            "2026-12-17": [service("lunch", "ordered")],
            "2026-12-18": [service("lunch", "available", "Pierogi")],
        },
        "k2": {"2026-12-16": [service("lunch", "ordered", "Krupnik")]},
    }
    await _setup(hass, entry, freezer, "2026-12-16")

    assert entry.state is ConfigEntryState.LOADED
    assert len(hass.states.async_all("sensor")) == 14
    assert len(dr.async_get(hass).devices) == 2
    assert _opis(hass, "k1", "dzis") == "Obiad: Zupa, Ryba"
    assert _state(hass, "k1", "dzis") == "Obiad zamówiony"
    assert _opis(hass, "k1", "sroda") == "Obiad: Zupa, Ryba"
    assert _state(hass, "k1", "jutro") == "Obiad zamówiony, brak jadłospisu"
    assert _state(hass, "k1", "piatek") == "Brak zamówienia"
    assert _state(hass, "k1", "poniedzialek") == "Brak posiłków"
    assert _opis(hass, "k2", "dzis") == "Obiad: Krupnik"
    # Jedno logowanie wystarcza na wszystkie dzieci.
    assert fake.calls.count("/auth/signin") == 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.parametrize(
    ("day", "today", "tomorrow", "monday"),
    [
        ("2026-12-18", "Obiad: Piątek", "Brak posiłków", "Obiad: Poniedziałek"),
        ("2026-12-19", "Brak posiłków", "Brak posiłków", "Obiad: Poniedziałek"),
        ("2026-12-20", "Brak posiłków", "Obiad: Nowy", "Obiad: Poniedziałek"),
        ("2026-12-21", "Obiad: Nowy", "Brak posiłków", "Obiad: Nowy"),
    ],
)
async def test_weekend_and_week_change(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    day: str,
    today: str,
    tomorrow: str,
    monday: str,
) -> None:
    """Dziś i jutro na granicy tygodni."""
    fake.days["k1"] = {
        "2026-12-14": [service("lunch", "ordered", "Poniedziałek")],
        "2026-12-18": [service("lunch", "ordered", "Piątek")],
        "2026-12-21": [service("lunch", "ordered", "Nowy")],
    }
    await _setup(hass, entry, freezer, day)
    assert _opis(hass, "k1", "dzis") == today
    assert _opis(hass, "k1", "jutro") == tomorrow
    assert _opis(hass, "k1", "poniedzialek") == monday


async def test_refresh_right_after_local_midnight(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Zmiana dnia nie czeka na zwykłe odświeżenie."""
    fake.days["k1"] = {
        "2026-12-16": [service("lunch", "ordered", "Środa")],
        "2026-12-17": [service("lunch", "ordered", "Czwartek")],
    }
    await _setup(hass, entry, freezer, "2026-12-16")
    # 23:30 czasu lokalnego; wszystkie zwykłe odświeżenia już się odbyły.
    freezer.move_to(datetime(2026, 12, 16, 22, 30, tzinfo=UTC))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _opis(hass, "k1", "dzis") == "Obiad: Środa"

    freezer.move_to(datetime(2026, 12, 16, 23, 1, 0, tzinfo=UTC))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _opis(hass, "k1", "dzis") == "Obiad: Czwartek"


async def test_kid_added_and_removed(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Lista dzieci zmienia się bez restartu, a powrót dziecka działa."""
    await _setup(hass, entry, freezer, "2026-12-16")
    original = fake.kids
    fake.kids = [original[0], kid("k3", "Nowe Dziecko")]
    await _tick(hass, freezer)
    assert _state(hass, "k2", "dzis") is None
    assert _state(hass, "k3", "dzis") == "Brak posiłków"
    assert len(dr.async_get(hass).devices) == 2

    fake.kids = original
    await _tick(hass, freezer)
    assert _state(hass, "k2", "dzis") == "Brak posiłków"
    assert _state(hass, "k3", "dzis") is None


async def test_one_broken_kid_does_not_affect_others(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Awaria dotyczy tylko jednego dziecka."""
    fake.broken_kids = {"k2"}
    await _setup(hass, entry, freezer, "2026-12-16")
    assert _state(hass, "k1", "dzis") == "Brak posiłków"
    assert _state(hass, "k2", "dzis") == "unavailable"
    fake.broken_kids = set()
    await _tick(hass, freezer)
    assert _state(hass, "k2", "dzis") == "Brak posiłków"


async def test_outage_keeps_devices(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Awaria serwisu nie usuwa urządzeń."""
    await _setup(hass, entry, freezer, "2026-12-16")
    fake.fail_status = 503
    await _tick(hass, freezer)
    assert _state(hass, "k1", "dzis") == "unavailable"
    assert len(dr.async_get(hass).devices) == 2


async def test_expired_session_is_refreshed_without_sign_in(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Najpierw refresh, logowanie dopiero gdy zawiedzie."""
    await _setup(hass, entry, freezer, "2026-12-16")
    fake.session_valid = False
    await _tick(hass, freezer)
    assert _state(hass, "k1", "dzis") == "Brak posiłków"
    assert fake.calls.count("/auth/refresh-token") == 1
    assert fake.calls.count("/auth/signin") == 1

    fake.session_valid = False
    fake.refresh_works = False
    await _tick(hass, freezer)
    assert _state(hass, "k1", "dzis") == "Brak posiłków"
    assert fake.calls.count("/auth/signin") == 2


async def test_wrong_password_starts_reauth(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Zmienione hasło uruchamia ponowne logowanie."""
    fake.password = "inne"
    await _setup(hass, entry, freezer, "2026-12-16")
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_rate_limit_retries_later(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Limit żądań to błąd przejściowy, nie błąd hasła."""
    fake.fail_status = 429
    await _setup(hass, entry, freezer, "2026-12-16")
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not hass.config_entries.flow.async_progress()


async def test_two_parent_accounts(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Drugie konto nie usuwa dzieci pierwszego."""
    await _setup(hass, entry, freezer, "2026-12-16")
    fake.kids = [kid("k9", "Dziecko Drugiego Konta")]
    second = MockConfigEntry(domain=DOMAIN, unique_id="user-2", data=dict(entry.data))
    second.add_to_hass(hass)
    await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "k1", "dzis") == "Brak posiłków"
    assert _state(hass, "k9", "dzis") == "Brak posiłków"
