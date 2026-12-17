"""Test karty Markdown opublikowanej w README."""

from pathlib import Path

import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import FakeService, service

README = Path(__file__).parent.parent / "README.md"


async def test_readme_card_renders_table(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Jeden wiersz na dzień, jedna kolumna na dziecko, dziś pogrubione."""
    fake.days["k1"] = {
        "2026-12-15": [service("lunch", "ordered", "Zupa")],
        "2026-12-16": [service("lunch", "ordered", "Ryba")],
    }
    fake.broken_kids = {"k2"}
    await hass.config.async_set_time_zone("Europe/Warsaw")
    freezer.move_to("2026-12-16T11:00:00+00:00")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    block = README.read_text("utf-8").split("```yaml\n")[1].split("```")[0]
    card = yaml.safe_load(block)
    rendered = Template(card["content"], hass).async_render(parse_result=False)
    assert rendered.strip().splitlines() == [
        "| Dzień | Ala Testowa | Jan Testowy |",
        "|:--|:--|:--|",
        "| Poniedziałek | Brak posiłków | brak danych |",
        "| Wtorek | Obiad: Zupa | brak danych |",
        "| **Środa** | **Obiad: Ryba** | **brak danych** |",
        "| Czwartek | Brak posiłków | brak danych |",
        "| Piątek | Brak posiłków | brak danych |",
    ]
