"""Testy parsera i opisów."""

from datetime import date

from custom_components.czarne_termosy.menu import (
    day_attributes,
    describe_day,
    parse_kids,
    parse_week,
    summarize_day,
)

from .conftest import kid, service

DAY = date(2026, 12, 14)


def _day(*services: dict) -> tuple:
    return parse_week({"days": [{"date": "2026-12-14", "services": list(services)}]})[
        DAY
    ]


def test_ordered_meals_are_joined() -> None:
    """Pokazujemy tylko zamówione posiłki."""
    services = _day(
        service("breakfast", "ordered", "Owsianka"),
        service("lunch", "ordered", "Zupa", "Ryba"),
        service("afternoon_snack", "available", "Kisiel"),
    )
    assert describe_day(services) == "Śniadanie: Owsianka • Obiad: Zupa, Ryba"
    assert summarize_day(services) == "Zamówione: śniadanie, obiad"
    attributes = day_attributes(DAY, services)
    assert attributes["opis"] == describe_day(services)
    assert attributes["status"] == "zamówione"
    assert len(attributes["posilki"]) == 2
    assert attributes["jadlospis"][2] == {
        "posilek": "Podwieczorek",
        "stan": "można zamówić",
        "dania": ["Kisiel"],
        "alergeny": ["SELER"],
    }


def test_missing_menu_order_and_day() -> None:
    """Przypadki bez dań."""
    assert (
        describe_day(_day(service("lunch", "ordered")))
        == "Obiad: zamówiony, brak jadłospisu"
    )
    assert (
        describe_day(_day(service("breakfast", "ordered")))
        == "Śniadanie: zamówione, brak jadłospisu"
    )
    assert describe_day(_day(service("lunch", "unavailable", "Zupa"))) == (
        "Brak zamówienia"
    )
    assert describe_day(()) == summarize_day(()) == "Brak posiłków"
    assert summarize_day(_day(service("lunch", "ordered", "Zupa"))) == (
        "Obiad zamówiony"
    )
    assert summarize_day(_day(service("breakfast", "ordered"))) == (
        "Śniadanie zamówione, brak jadłospisu"
    )


def test_state_fits_home_assistant_limit() -> None:
    """HA odrzuca stany dłuższe niż 255 znaków."""
    services = _day(service("nieznany" * 50, "ordered", "Zupa" * 100))
    assert len(summarize_day(services)) == 255
    assert len(describe_day(services)) > 255


def test_unknown_values_do_not_break_parsing() -> None:
    """Nowe typy i stany po stronie serwisu."""
    services = _day(service("kolacja", "ordered", "Kanapka"), service("lunch", "nowy"))
    assert describe_day(services) == "kolacja: Kanapka"


def test_only_active_catering_kids() -> None:
    """Pomijamy dzieci nieaktywne, usunięte i bez cateringu."""
    kids = parse_kids(
        [
            kid("1", "A"),
            kid("2", "B", is_active=False),
            kid("3", "C", is_deleted=True),
            kid("4", "D", uses_catering=False),
        ]
    )
    assert [k.id for k in kids] == ["1"]
