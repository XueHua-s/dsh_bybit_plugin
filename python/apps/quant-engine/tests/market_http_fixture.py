"""Authenticate in-process service tests with an ephemeral local principal."""

from __future__ import annotations

import secrets
from functools import partial
from typing import TYPE_CHECKING

import httpx
from fastapi import FastAPI
from quant_engine.api import create_app
from quant_engine.local_capability import MARKET_CAPABILITY_SESSION
from quant_engine.paper_config import Capability

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

MARKET_AUTHORITY = "127.0.0.1:8765"
MARKET_CAPABILITY = Capability(secrets.token_urlsafe(48).encode("ascii"), MARKET_CAPABILITY_SESSION)
MARKET_HEADERS = {"Authorization": f"Bearer {MARKET_CAPABILITY.token.decode('ascii')}"}
create_test_app = partial(create_app, authority=MARKET_AUTHORITY, capability=MARKET_CAPABILITY)


def market_client(app: FastAPI) -> TestClient:
    from fastapi.testclient import TestClient

    return TestClient(app, base_url=f"http://{MARKET_AUTHORITY}", headers=MARKET_HEADERS)


def async_market_client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=f"http://{MARKET_AUTHORITY}", headers=MARKET_HEADERS
    )
