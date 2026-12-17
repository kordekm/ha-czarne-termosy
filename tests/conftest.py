"""Atrapa serwisu i wspólne fixture'y. Wszystkie dane są zmyślone."""

from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

import pytest
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.czarne_termosy.const import CONF_BASE_URL, DOMAIN

BASE_URL = "https://termosy.example.com"
USER_ID = "user-1"
CREDENTIALS = {
    CONF_EMAIL: "rodzic@example.com",
    CONF_PASSWORD: "tajne",
    CONF_BASE_URL: BASE_URL,
}


def kid(kid_id: str, name: str, **extra: Any) -> dict[str, Any]:
    """Dziecko w formacie serwisu."""
    return {
        "id": kid_id,
        "name": name,
        "is_active": True,
        "is_deleted": False,
        "uses_catering": True,
        "school": {"name": "Szkoła testowa"},
        **extra,
    }


def service(service_type: str, state: str, *dishes: str) -> dict[str, Any]:
    """Posiłek w formacie serwisu."""
    return {
        "service_type": service_type,
        "state": state,
        "price": 20,
        "items": [
            {"course": "main", "name": dish, "allergens": [{"name": "SELER"}]}
            for dish in dishes
        ],
    }


class FakeService:
    """Minimalna atrapa API z sesją, limitem i awariami."""

    def __init__(self, mocker: AiohttpClientMocker) -> None:
        """Podłącz atrapę."""
        self.user_id = USER_ID
        self.password = CREDENTIALS[CONF_PASSWORD]
        self.kids = [kid("k1", "Ala Testowa"), kid("k2", "Jan Testowy")]
        self.days: dict[str, dict[str, list[dict[str, Any]]]] = {}
        self.session_valid = False
        self.refresh_works = True
        self.broken_kids: set[str] = set()
        self.fail_status: int | None = None
        self.calls: list[str] = []
        pattern = re.compile(rf"^{re.escape(BASE_URL)}/api/.*")
        mocker.get(pattern, side_effect=self._handle)
        mocker.post(pattern, side_effect=self._handle)

    async def _handle(self, method: str, url: Any, data: Any) -> Any:
        path = url.path.removeprefix("/api")
        self.calls.append(path)

        def reply(status: int, body: Any = None, **kwargs: Any) -> Any:
            return AiohttpClientMockResponse(
                method,
                url,
                status=status,
                json={"success": status < 300, "message": "test", "data": body},
                **kwargs,
            )

        if self.fail_status:
            return reply(self.fail_status, headers={"Retry-After": "600"})
        if path == "/auth/signin":
            if data["password"] != self.password:
                return reply(401)
            self.session_valid = True
            return reply(200, {"user": {"id": self.user_id}})
        if path == "/auth/refresh-token":
            self.session_valid = self.refresh_works
            return reply(200 if self.refresh_works else 401)
        if not self.session_valid:
            return reply(401)
        if path == "/kid/my":
            return reply(200, self.kids)
        assert path == "/menu/week"
        kid_id = url.query["kidId"]
        if kid_id in self.broken_kids:
            return reply(500)
        monday = date.fromisoformat(url.query["date"])
        assert monday.weekday() == 0
        week = [(monday + timedelta(days=i)).isoformat() for i in range(5)]
        days = self.days.get(kid_id, {})
        return reply(
            200,
            {"days": [{"date": d, "services": days[d]} for d in week if d in days]},
        )


@pytest.fixture(autouse=True)
def _enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Pozwól ładować custom_components."""


@pytest.fixture
def fake(aioclient_mock: AiohttpClientMocker) -> FakeService:
    """Atrapa serwisu."""
    return FakeService(aioclient_mock)


@pytest.fixture
def entry() -> MockConfigEntry:
    """Wpis konfiguracji."""
    return MockConfigEntry(
        domain=DOMAIN, unique_id=USER_ID, data=CREDENTIALS, title="rodzic@example.com"
    )
