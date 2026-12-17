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
ORDERED_FORMS = {"breakfast": "zamówione"}
ORDERED_FORM_DEFAULT = "zamówiony"
TEXT_WITHOUT_MENU = "brak jadłospisu"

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

    @property
    def ordered_form(self) -> str:
        """„Zamówiony” w rodzaju zgodnym z nazwą posiłku."""
        return ORDERED_FORMS.get(self.type, ORDERED_FORM_DEFAULT)

    def describe(self) -> str:
        """Pełny opis zamówionego posiłku."""
        details = ", ".join(self.dishes) or f"{self.ordered_form}, {TEXT_WITHOUT_MENU}"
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


def summarize_day(services: tuple[Service, ...]) -> str:
    """Krótki stan sensora; dania są w atrybutach."""
    if not services:
        return TEXT_NO_MEALS
    ordered = [service for service in services if service.ordered]
    if not ordered:
        return TEXT_NOT_ORDERED
    if len(ordered) == 1:
        text = f"{ordered[0].name} {ordered[0].ordered_form}"
    else:
        text = "Zamówione: " + ", ".join(service.name.lower() for service in ordered)
    if not any(service.dishes for service in ordered):
        text += f", {TEXT_WITHOUT_MENU}"
    return text[:MAX_STATE_LENGTH]


def describe_day(services: tuple[Service, ...]) -> str:
    """Pełny opis dnia jednym zdaniem, np. do komunikatu głosowego."""
    ordered = [service.describe() for service in services if service.ordered]
    return " • ".join(ordered) or summarize_day(services)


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
        "opis": describe_day(services),
        "posilki": [service.as_dict() for service in ordered],
        "jadlospis": [service.as_dict() for service in services],
    }
