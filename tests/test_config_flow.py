"""Testy dodawania konta."""

import pytest
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.czarne_termosy.config_flow import normalize_base_url
from custom_components.czarne_termosy.const import CONF_BASE_URL, DOMAIN

from .conftest import CREDENTIALS, USER_ID, FakeService


async def _submit(hass: HomeAssistant, data: dict) -> dict:
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], data)
    await hass.async_block_till_done()
    return result


async def test_create_entry(hass: HomeAssistant, fake: FakeService) -> None:
    """Poprawne dane tworzą wpis."""
    result = await _submit(
        hass, {**CREDENTIALS, CONF_BASE_URL: CREDENTIALS[CONF_BASE_URL] + "/pl/login"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == CREDENTIALS
    assert result["result"].unique_id == USER_ID


async def test_errors_and_recovery(hass: HomeAssistant, fake: FakeService) -> None:
    """Po błędzie można poprawić dane w tym samym oknie."""
    result = await _submit(hass, {**CREDENTIALS, CONF_PASSWORD: "złe"})
    assert result["errors"] == {"base": "invalid_auth"}

    async def retry(data: dict) -> dict:
        return await hass.config_entries.flow.async_configure(result["flow_id"], data)

    fake.fail_status = 429
    assert (await retry(CREDENTIALS))["errors"] == {"base": "rate_limited"}
    fake.fail_status = 500
    assert (await retry(CREDENTIALS))["errors"] == {"base": "cannot_connect"}
    insecure = {**CREDENTIALS, CONF_BASE_URL: "http://termosy.example.com"}
    assert (await retry(insecure))["errors"] == {CONF_BASE_URL: "invalid_url"}
    fake.fail_status = None
    assert (await retry(CREDENTIALS))["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_duplicate_account(
    hass: HomeAssistant, fake: FakeService, entry: MockConfigEntry
) -> None:
    """Tego samego konta nie dodamy dwa razy."""
    entry.add_to_hass(hass)
    result = await _submit(hass, CREDENTIALS)
    assert result["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("user_id", "reason", "password"),
    [
        (USER_ID, "reauth_successful", "nowe"),
        ("obcy", "unique_id_mismatch", CREDENTIALS[CONF_PASSWORD]),
    ],
)
async def test_reauth(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    user_id: str,
    reason: str,
    password: str,
) -> None:
    """Nowe hasło zapisujemy tylko dla tego samego konta."""
    entry.add_to_hass(hass)
    fake.user_id = user_id
    fake.password = "nowe"
    flow = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_PASSWORD: "nowe"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == reason
    assert entry.data[CONF_PASSWORD] == password


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("https://a.pl/pl/login?x=1", "https://a.pl"),
        (" https://a.pl ", "https://a.pl"),
        ("http://a.pl", None),
        ("a.pl", None),
        ("", None),
    ],
)
def test_normalize_base_url(value: str, expected: str | None) -> None:
    """Przyjmujemy tylko HTTPS i bierzemy sam adres serwera."""
    assert normalize_base_url(value) == expected
