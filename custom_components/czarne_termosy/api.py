"""Klient API serwisu Czarne Termosy. Tylko odczyt, bez zależności od HA."""

from __future__ import annotations

from datetime import date
from typing import Any

import aiohttp

from .menu import Kid, Menu, parse_kids, parse_week

TIMEOUT = aiohttp.ClientTimeout(total=30)
HEADERS = {"X-Requested-With": "sklepik"}


class CzarneTermosyError(Exception):
    """Błąd komunikacji z serwisem."""


class CzarneTermosyAuthError(CzarneTermosyError):
    """Serwis odrzucił dane logowania."""


class CzarneTermosyRateLimitError(CzarneTermosyError):
    """Przekroczony limit żądań."""

    def __init__(self, retry_after: float | None) -> None:
        """Zapamiętaj, po ilu sekundach wolno ponowić."""
        super().__init__("Przekroczony limit żądań")
        self.retry_after = retry_after


class CzarneTermosyClient:
    """Klient oparty na ciasteczkach sesji; wymaga własnej sesji aiohttp."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        email: str,
        password: str,
    ) -> None:
        """Utwórz klienta."""
        self._session = session
        self._api_url = f"{base_url.rstrip('/')}/api"
        self._email = email
        self._password = password
        self._signed_in = False

    async def async_sign_in(self) -> str:
        """Zaloguj się i zwróć identyfikator użytkownika."""
        self._signed_in = False
        status, payload = await self._async_send(
            "POST",
            "/auth/signin",
            json={"email": self._email, "password": self._password},
        )
        if status in (400, 401, 403, 422):
            raise CzarneTermosyAuthError(_message(status, payload))
        data = _unwrap(status, payload)
        try:
            user_id = data["user"]["id"]
        except (KeyError, TypeError) as err:
            raise CzarneTermosyError("Nieoczekiwana odpowiedź logowania") from err
        self._signed_in = True
        return user_id

    async def async_get_kids(self) -> list[Kid]:
        """Pobierz dzieci korzystające z cateringu."""
        data = await self._async_get("/kid/my")
        try:
            return parse_kids(data)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise CzarneTermosyError("Nieoczekiwany format listy dzieci") from err

    async def async_get_week(self, kid_id: str, day: date) -> Menu:
        """Pobierz jadłospis tygodnia zawierającego podany dzień."""
        data = await self._async_get(
            "/menu/week", {"kidId": kid_id, "date": day.isoformat()}
        )
        try:
            return parse_week(data)
        except (AttributeError, KeyError, TypeError, ValueError) as err:
            raise CzarneTermosyError("Nieoczekiwany format jadłospisu") from err

    async def _async_get(self, path: str, params: dict[str, str] | None = None) -> Any:
        if not self._signed_in:
            await self.async_sign_in()
        status, payload = await self._async_send("GET", path, params=params)
        if status == 401:
            # Logowanie ma niski limit prób, więc najpierw odświeżamy sesję.
            if not await self._async_refresh():
                await self.async_sign_in()
            status, payload = await self._async_send("GET", path, params=params)
        return _unwrap(status, payload)

    async def _async_refresh(self) -> bool:
        status, payload = await self._async_send("POST", "/auth/refresh-token", json={})
        return status < 300 and bool(payload.get("success"))

    async def _async_send(
        self, method: str, path: str, **kwargs: Any
    ) -> tuple[int, dict[str, Any]]:
        try:
            async with self._session.request(
                method,
                f"{self._api_url}{path}",
                headers=HEADERS,
                timeout=TIMEOUT,
                # Nie wysyłaj hasła pod adres z przekierowania.
                allow_redirects=False,
                **kwargs,
            ) as response:
                status = response.status
                if status == 429:
                    raise CzarneTermosyRateLimitError(
                        _retry_after(response.headers.get("Retry-After"))
                    )
                payload = await response.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CzarneTermosyError(f"Błąd połączenia: {err!r}") from err
        except ValueError as err:
            raise CzarneTermosyError("Serwis nie zwrócił danych JSON") from err
        if not isinstance(payload, dict):
            raise CzarneTermosyError(f"Nieoczekiwana odpowiedź (HTTP {status})")
        return status, payload


def _unwrap(status: int, payload: dict[str, Any]) -> Any:
    if not 200 <= status < 300 or not payload.get("success"):
        raise CzarneTermosyError(_message(status, payload))
    return payload.get("data")


def _message(status: int, payload: dict[str, Any]) -> str:
    return f"HTTP {status}: {payload.get('message') or 'brak opisu'}"


def _retry_after(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None
