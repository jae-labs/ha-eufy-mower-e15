"""Run E15 tests against local Home Assistant test doubles, with no network access."""

from __future__ import annotations

import socket

import pytest
from ha_stubs import install

install()


@pytest.fixture(autouse=True)
def block_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail closed if a test accidentally tries to reach a real network service."""
    def blocked(*args, **kwargs):
        pytest.fail("Network calls must be mocked in E15 tests")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket.socket, "connect_ex", blocked)
    monkeypatch.setattr(socket.socket, "sendto", blocked)
