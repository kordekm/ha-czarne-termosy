"""Stałe integracji Czarne Termosy."""

from datetime import timedelta

DOMAIN = "czarne_termosy"

CONF_BASE_URL = "base_url"
DEFAULT_BASE_URL = "https://termosy.dziub.io"

UPDATE_INTERVAL = timedelta(hours=3)
