"""Model danych i opis posiłków. Bez zależności od Home Assistanta."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

MAX_STATE_LENGTH = 255

STATE_ORDERED = "ordered"

TEXT_NO_MEALS = "Brak posiłków"
TEXT_NOT_ORDERED = "Brak zamówienia"

STATUS_ORDERED = "zamówione"
STATUS_NOT_ORDERED = "brak zamówienia"
STATUS_NO_MEALS = "brak posiłków"

SERVICE_NAMES = {
    "breakfast": "Śniadanie",
    "lunch": "Obiad",
    "afternoon_snack": "Podwieczorek",
    "package": "Pakiet",
}
ORDERED_WITHOUT_MENU = {
    "breakfast": "zamówione, brak jadłospisu",
}
ORDERED_WITHOUT_MENU_DEFAULT = "zamówiony, brak jadłospisu"

SERVICE_STATES = {
    STATE_ORDERED: "zamówione",
    "available": "można zamówić",
    "unavailable": "niedostępne",
}


@dataclass(frozen=True, slots=True)
class Kid:
    """Dziecko przypisane do konta rodzica."""

    id: str
    name: str
    school: str | None


@dataclass(frozen=True, slots=True)
class Service:
    """Jeden posiłek (np. obiad) danego dnia."""

    type: str
    state: str
    dishes: tuple[str, ...]
    allergens: tuple[str, ...]

    @property
    def name(self) -> str:
        """Polska nazwa posiłku."""
        return SERVICE_NAMES.get(self.type, self.type)

    @property
    def ordered(self) -> bool:
        """Czy posiłek jest zamówiony."""
        return self.state == STATE_ORDERED

    def describe(self) -> str:
        """Opis zamówionego posiłku."""
        details = ", ".join(self.dishes) or ORDERED_WITHOUT_MENU.get(
            self.type, ORDERED_WITHOUT_MENU_DEFAULT
        )
        return f"{self.name}: {details}"

    def as_dict(self) -> dict[str, Any]:
        """Postać do atrybutów encji."""
        return {
            "posilek": self.name,
            "stan": SERVICE_STATES.get(self.state, self.state),
            "dania": list(self.dishes),
            "alergeny": list(self.allergens),
        }


# Dzień nieobecny w odpowiedzi serwisu to dzień bez posiłków.
type Menu = dict[date, tuple[Service, ...]]


def parse_kids(data: list[dict[str, Any]]) -> list[Kid]:
    """Zwróć aktywne dzieci korzystające z cateringu."""
    return [
        Kid(
            id=raw["id"],
            name=raw.get("name")
            or f"{raw['first_name']} {raw.get('last_name') or ''}".strip(),
            school=(raw.get("school") or {}).get("name"),
        )
        for raw in data
        if raw.get("is_active", True)
        and not raw.get("is_deleted", False)
        and raw.get("uses_catering", True)
    ]


def parse_week(data: dict[str, Any]) -> Menu:
    """Zamień odpowiedź /menu/week na posiłki według daty."""
    return {
        date.fromisoformat(day["date"]): tuple(
            _parse_service(service) for service in day.get("services") or []
        )
        for day in data["days"]
    }


def _parse_service(raw: dict[str, Any]) -> Service:
    items = raw.get("items") or []
    allergens = {
        allergen["name"] for item in items for allergen in item.get("allergens") or []
    }
    return Service(
        type=raw["service_type"],
        state=raw["state"],
        dishes=tuple(item["name"] for item in items),
        allergens=tuple(sorted(allergens)),
    )


def describe_day(services: tuple[Service, ...]) -> str:
    """Stan sensora: co dziecko zje danego dnia."""
    if not services:
        return TEXT_NO_MEALS
    text = " • ".join(service.describe() for service in services if service.ordered)
    if not text:
        return TEXT_NOT_ORDERED
    if len(text) > MAX_STATE_LENGTH:
        return text[: MAX_STATE_LENGTH - 1].rstrip() + "…"
    return text


def day_attributes(day: date, services: tuple[Service, ...]) -> dict[str, Any]:
    """Atrybuty sensora dla danego dnia."""
    ordered = [service for service in services if service.ordered]
    if ordered:
        status = STATUS_ORDERED
    elif services:
        status = STATUS_NOT_ORDERED
    else:
        status = STATUS_NO_MEALS
    return {
        "data": day.isoformat(),
        "status": status,
        "posilki": [service.as_dict() for service in ordered],
        "jadlospis": [service.as_dict() for service in services],
    }
