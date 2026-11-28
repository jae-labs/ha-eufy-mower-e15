"""Tests for Eufy Lawn Mower E15 CleanTuyaClient and E15State."""

from __future__ import annotations

import asyncio

import pytest

from custom_components.eufy_mower_e15.api.client import (
    CleanTuyaClient,
    E15State,
    EufyCleanError,
    compute_tuya_sign,
    encrypt_clean_uid_password,
    parse_tuya_dps,
)
from custom_components.eufy_mower_e15.const import TUYA_PRODUCT_ID_E15


def test_compute_tuya_sign_deterministic() -> None:
    query = {
        "a": "tuya.m.device.dp.get",
        "v": "1.0",
        "time": "1700000000",
        "requestId": "req-1",
        "clientId": "yx5v9uc3ef9wg3v9atje",
        "deviceId": "8534c8ec0ed01234",
        "appVersion": "2.4.0",
        "lang": "en",
        "os": "Android",
        "ttid": "android",
        "et": "0.0.1",
        "sid": "sid-1",
        "platform": "ignored_by_signer",
    }
    sig1 = compute_tuya_sign(query, '{"devId":"d1"}')
    sig2 = compute_tuya_sign({**query, "platform": "different"}, '{"devId":"d1"}')
    assert sig1 == sig2
    assert len(sig1) == 64


def test_encrypt_clean_uid_password_rsa() -> None:
    # Small RSA modulus (p=61, q=53 -> n=3233, e=17) just to verify modular exp & padding
    # Use a 256-bit modulus in practice; here check a large modulus so md5 fits < n
    modulus = str((1 << 260) - 5)
    enc = encrypt_clean_uid_password("eh-123456", modulus, "65537")
    assert len(enc) % 2 == 0
    assert int(enc, 16) > 0


def test_parse_tuya_dps_and_apply_e15_state() -> None:
    dps = parse_tuya_dps(
        {
            "8": 100,
            "26": 70,
            "47": False,
            "101": True,
            "109": 62,
            "110": 50,
            "118": 100,
            "125": 420,
            "126": 13312,
            "128": True,
            "130": True,
            "131": -15,
            "132": True,
            "133": False,
            "134": "Wifi",
            "137": True,
            "139": 50,
            "140": True,
            "141": False,
            "bad": "ignored",
            "0": 99,
            "99": {"nested": "ignored"},
        }
    )
    assert 0 not in dps
    assert 99 not in dps

    state = E15State(dev_id="dev-1", name="Lawn Mower")
    state.apply_dps(dps)
    assert state.battery == 100
    assert state.volume == 70
    assert state.child_lock is False
    assert state.rain_auto_return is True
    assert state.wifi_signal == 62
    assert state.cut_height == 50
    assert state.map_save_progress == 100
    assert state.station_used_time == 420
    assert state.blade_used_time == 13312
    assert state.edge_trim is True
    assert state.work_angle_enabled is True
    assert state.work_angle == -15
    assert state.smart_no_go_zones is True
    assert state.bird_view_capture is False
    assert state.network == "Wifi"
    assert state.cellular_enabled is True
    assert state.edge_distance == 50
    assert state.gps_anti_theft is True
    assert state.sparse_lawn_optimization is False


def test_discover_and_send_command() -> None:
    client = CleanTuyaClient(None, "user@example.com", "pw")  # type: ignore[arg-type]
    client._sid = "sid-1"
    client._clean_uid = "eh-1"

    published: list[dict] = []

    async def fake_call_tuya(action, payload, *, version="1.0", gid=None):
        if action == "tuya.m.location.list":
            return [{"groupId": 42}]
        if action == "tuya.m.my.group.device.list":
            assert gid == 42
            return [
                {
                    "devId": "e15-dev-id",
                    "name": "Backyard Mower",
                    "productId": TUYA_PRODUCT_ID_E15,
                    "verSw": "1.2.3",
                    "isOnline": True,
                },
                {
                    "devId": "other-dev-id",
                    "name": "Other Vacuum",
                    "productId": "other_product",
                },
            ]
        if action == "tuya.m.my.shared.device.list":
            return []
        if action == "tuya.m.device.dp.publish":
            published.append(payload)
            return True
        raise AssertionError(f"Unexpected action: {action}")

    client._call_tuya = fake_call_tuya  # type: ignore[method-assign]

    devices = asyncio.run(client.discover_e15_devices())
    assert len(devices) == 1
    assert devices[0].dev_id == "e15-dev-id"
    assert devices[0].name == "Backyard Mower"

    asyncio.run(client.send_command("e15-dev-id", "start"))
    assert published == [
        {"devId": "e15-dev-id", "gwId": "e15-dev-id", "uid": "eh-1", "dps": {"1": True}}
    ]

    with pytest.raises(EufyCleanError):
        asyncio.run(client.send_command("e15-dev-id", "unknown"))
