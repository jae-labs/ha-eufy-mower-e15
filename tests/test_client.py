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
from custom_components.eufy_mower_e15.const import (
    DP_BATTERY,
    DP_BLADE_USED_TIME,
    DP_MOW_HEIGHT,
    DP_SAVE_MAP_PROGRESS,
    DP_STATION_USED_TIME,
    DP_WORK_ANGLE,
    TUYA_PRODUCT_ID_E15,
)


def test_compute_tuya_sign_matches_reference_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.eufy_mower_e15.api.client._SIGNING_KEY", b"fixture-signing-key")
    query = {"v": "1.0", "deviceId": "fixture-device", "a": "fixture.method"}
    body = '{"devId":"fixture-device"}'
    # OpenSSL MD5 and HMAC-SHA256 with a reference canonical string.
    expected = "0105d2323eb206b3ebecad521e68cc17e67f16507c9437a9f0a38c67b797688f"
    assert compute_tuya_sign(query, body) == expected
    assert compute_tuya_sign({**query, "platform": "ignored"}, body) == expected
    # An authenticated request must bind the session ID into its signature.
    assert compute_tuya_sign({**query, "sid": "fixture-session"}, body) == (
        "3e68e05134cafdacca2d461701935e3d70b2f7ae9e327e3434664dc6edd62fdd"
    )


def test_encrypt_clean_uid_password_matches_reference_vector(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("custom_components.eufy_mower_e15.api.client._PASSWORD_KEY", bytes(range(16)))
    monkeypatch.setattr("custom_components.eufy_mower_e15.api.client._PASSWORD_IV", bytes(range(16, 32)))
    # OpenSSL AES-CBC and MD5, followed by modular exponentiation with a synthetic modulus.
    modulus = str((1 << 260) - 5)
    assert (
        encrypt_clean_uid_password("eh-fixture", modulus, "65537")
        == "0801fb498b9213df427430eecb41f936c7f5c2d617d3e56264fb8f27661b93b7e9"
    )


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


@pytest.mark.parametrize(("battery", "progress"), [(-1, 101), (101, -1), (-0.5, 100.5)])
def test_invalid_percentages_keep_prior_readings_without_discarding_a_valid_sibling(
    battery, progress
) -> None:
    state = E15State("mower-1", "Garden")
    state.apply_dps({DP_BATTERY: 72, DP_SAVE_MAP_PROGRESS: 45, DP_MOW_HEIGHT: 50})

    report = {str(DP_BATTERY): battery, str(DP_SAVE_MAP_PROGRESS): progress, str(DP_MOW_HEIGHT): 51}
    state.apply_dps(parse_tuya_dps(report))
    assert state.cut_height == 51
    assert (state.battery, state.map_save_progress) == (72, 45)

    state.apply_dps({DP_BATTERY: 0, DP_SAVE_MAP_PROGRESS: "100"})
    assert (state.battery, state.map_save_progress) == (0, 100)
    state.apply_dps({DP_BATTERY: "100", DP_SAVE_MAP_PROGRESS: 0})
    assert (state.battery, state.map_save_progress) == (100, 0)


@pytest.mark.parametrize(("blade", "station"), [(-1, -0.5), (-0.5, "-1")])
def test_negative_use_times_keep_prior_durations_but_preserve_signed_angles(blade, station) -> None:
    state = E15State("mower-1", "Garden")
    state.apply_dps({DP_BLADE_USED_TIME: 42, DP_STATION_USED_TIME: 16, DP_WORK_ANGLE: 4})

    report = {str(DP_BLADE_USED_TIME): blade, str(DP_STATION_USED_TIME): station, str(DP_WORK_ANGLE): -12}
    state.apply_dps(parse_tuya_dps(report))
    assert state.work_angle == -12
    assert (state.blade_used_time, state.station_used_time) == (42, 16)

    state.apply_dps({DP_BLADE_USED_TIME: 0, DP_STATION_USED_TIME: 17})
    assert (state.blade_used_time, state.station_used_time) == (0, 17)
    state.apply_dps({DP_BLADE_USED_TIME: 1, DP_STATION_USED_TIME: "0"})
    assert (state.blade_used_time, state.station_used_time) == (1, 0)
