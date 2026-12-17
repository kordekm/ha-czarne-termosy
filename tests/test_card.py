"""Test karty Markdown opublikowanej w README."""

from pathlib import Path

import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .conftest import FakeService, kid, service

README = Path(__file__).parent.parent / "README.md"


async def test_readme_card(
    hass: HomeAssistant,
    fake: FakeService,
    entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Wspólne menu łączymy, różne pokazujemy osobno."""
    lunch = service("lunch", "ordered", "Zupa", "/sos wegański")
    fake.days = {
        "k1": {
            "2026-12-16": [lunch],
            "2026-12-17": [
                service("breakfast", "ordered", "owsianka"),
                service("lunch", "ordered"),
            ],
        },
        "k2": {
            "2026-12-16": [lunch],
            "2026-12-17": [service("lunch", "available", "Ryba")],
        },
    }
    fake.kids.append(kid("k3", "Ola Testowa"))
    fake.broken_kids = {"k3"}
    await hass.config.async_set_time_zone("Europe/Warsaw")
    freezer.move_to("2026-12-16T11:00:00+00:00")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    block = README.read_text("utf-8").split("```yaml\n")[1].split("```")[0]
    card = yaml.safe_load(block)
    rendered = Template(card["content"], hass).async_render(parse_result=False)
    assert (
        rendered.strip()
        == """\
### Dziś, środa

**Ala, Jan**
- Zupa
- _Sos wegański_

**Ola**: Brak danych

### Jutro, czwartek

**Ala**

Śniadanie:

- Owsianka

Obiad:

- zamówione, brak jadłospisu

**Ola**: Brak danych

**Jan**: Brak zamówienia

### Ten tydzień

| | Pn | Wt | Śr | Cz | Pt |
|:--|:-:|:-:|:-:|:-:|:-:|
| Ala | – | – | ✅ | ✅ | – |
| Jan | – | – | ✅ | – | – |
| Ola | ? | ? | ? | ? | ? |"""
    )
