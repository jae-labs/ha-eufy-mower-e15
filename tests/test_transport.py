"""Offline behavior checks for E15 protocol boundaries and failure handling."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call
from urllib.parse import parse_qs, urlsplit

import pytest

from custom_components.eufy_mower_e15.api import client as protocol
from custom_components.eufy_mower_e15.api.client import (
    CleanTuyaClient,
    E15DeviceInfo,
    E15State,
    EufyCleanAuthError,
    EufyCleanError,
)
from custom_components.eufy_mower_e15.const import TUYA_PRODUCT_ID_E15

EMAIL = "fixture-user@example.invalid"
PASSWORD = "fixture-password"


def response(status, payload):
    """Match aiohttp's async response context manager without using sockets."""
    read = AsyncMock(return_value=payload)
    context = AsyncMock()
    context.__aenter__.return_value = SimpleNamespace(status=status, json=read)
    return context, read


def account(phone_code=None):
    info = {"id": 123}
    if phone_code is not None:
        info["phone_code"] = phone_code
    return {"access_token": "fixture-account-token", "user_info": info}


def region(sid="fixture-sid", url="https://region.tuyaeu.com/service"):
    return {"domain": {"mobileApiUrl": url}, "sid": sid}


@pytest.fixture
def offline_client():
    http = SimpleNamespace(
        get=Mock(side_effect=AssertionError("Unexpected GET")),
        post=Mock(side_effect=AssertionError("Unexpected POST")),
    )
    obj = CleanTuyaClient(http, EMAIL, PASSWORD)
    return obj, http


def test_state_rejects_bad_scalar_updates_but_keeps_valid_ones() -> None:
    state = E15State("mower", "Garden", battery=72, cut_height=45, network="Wifi", child_lock=True)
    state.apply_dps({8: "bad-int", 110: False, 134: "unexpected", 47: 1.5, 101: "TRUE", 128: "0"})
    assert (state.battery, state.cut_height, state.network, state.child_lock) == (72, 45, "Wifi", True)
    assert (state.rain_auto_return, state.edge_trim) == (True, False)
    assert protocol.parse_tuya_dps(["not", "a", "mapping"]) == {}
    assert protocol.parse_tuya_dps({8: 8, "-1": True, "2": None, "3": 3.5, "4": "reading"}) == {
        3: 3.5, 4: "reading",
    }


@pytest.mark.parametrize(
    ("codes", "waits", "error"),
    [
        ((429, 200), 1, None),
        ((429, 429), 1, "HTTP 429"),
        ((403,), 0, "HTTP 403"),
    ],
)
def test_http_post_uses_bounded_rate_limit_retry(offline_client, monkeypatch, codes, waits, error):
    obj, http = offline_client
    replies = [response(code, {"fixture": "ok"}) for code in codes]
    http.post.side_effect = [ctx for ctx, _ in replies]
    sleep = AsyncMock()
    monkeypatch.setattr(protocol.asyncio, "sleep", sleep)
    req = obj._post_json("https://fixture.invalid/api", headers={"fixture": "header"}, data=b"data")
    if error is None:
        assert asyncio.run(req) == {"fixture": "ok"}
        replies[-1][1].assert_awaited_once_with(content_type=None)
    else:
        with pytest.raises(EufyCleanError, match=error):
            asyncio.run(req)
        replies[-1][1].assert_not_awaited()
    assert sleep.await_args_list == [call(2)] * waits
    assert http.post.call_count == len(codes)
    for args, kwargs in http.post.call_args_list:
        assert args == ("https://fixture.invalid/api",)
        assert kwargs["headers"] == {"fixture": "header"}
        assert kwargs["data"] == b"data"
        assert kwargs["timeout"].total == 15
        assert kwargs["allow_redirects"] is False
    if waits:
        replies[0][1].assert_not_awaited()


@pytest.mark.parametrize(("sid", "gid"), [("fixture-sid", 42), ("", None)])
def test_tuya_request_keeps_group_out_of_payload(offline_client, monkeypatch, sid, gid):
    obj, _ = offline_client
    obj._sid = sid
    send = AsyncMock(return_value={"result": {"fixture": "ok"}})
    monkeypatch.setattr(obj, "_post_json", send)
    assert asyncio.run(obj._call_tuya("fixture.action", {"field": "value"}, version="2.1", gid=gid)) == {
        "fixture": "ok",
    }
    args = send.await_args.args
    kwargs = send.await_args.kwargs
    url = urlsplit(args[0])
    query = {key: values[0] for key, values in parse_qs(url.query).items()}
    assert (url.scheme, url.hostname, url.path) == ("https", "a1.tuyaeu.com", "/api.json")
    assert (query["a"], query["v"]) == ("fixture.action", "2.1")
    assert query.get("gid") == (str(gid) if gid is not None else None)
    assert query.get("sid") == (sid or None)
    body = parse_qs(kwargs["data"])["postData"][0]
    assert json.loads(body) == {"field": "value"}
    assert query.pop("sign") == protocol.compute_tuya_sign(query, body)
    assert kwargs["headers"]["content-type"] == "application/x-www-form-urlencoded"


@pytest.mark.parametrize(
    ("payload", "message"),
    [({"errorCode": "MOCK_ERROR"}, "MOCK_ERROR"), ({"errorCode": 12}, "unknown"), ([], "unknown")],
)
def test_tuya_error_does_not_masquerade_as_a_result(offline_client, monkeypatch, payload, message):
    obj, _ = offline_client
    monkeypatch.setattr(obj, "_post_json", AsyncMock(return_value=payload))
    with pytest.raises(EufyCleanError, match=message):
        asyncio.run(obj._call_tuya("fixture.action", {}))


@pytest.mark.parametrize("reply", [[], {}, {"access_token": "fixture"}, {"access_token": "fixture", "user_info": {}}])
def test_bad_account_response_never_starts_regional_auth(offline_client, monkeypatch, reply):
    obj, _ = offline_client
    to_tuya = AsyncMock()
    monkeypatch.setattr(obj, "_post_json", AsyncMock(return_value=reply))
    monkeypatch.setattr(obj, "_call_tuya", to_tuya)
    with pytest.raises(EufyCleanAuthError, match="account login failed"):
        asyncio.run(obj.login())
    assert not obj.logged_in
    to_tuya.assert_not_awaited()


@pytest.fixture
def login_fixture(offline_client, monkeypatch):
    obj, _ = offline_client
    post = AsyncMock(return_value=account())
    exchange = AsyncMock()
    encrypt = Mock(return_value="fixture-encrypted-value")
    monkeypatch.setattr(obj, "_post_json", post)
    monkeypatch.setattr(obj, "_call_tuya", exchange)
    monkeypatch.setattr(protocol, "encrypt_clean_uid_password", encrypt)
    return obj, post, exchange, encrypt


def token():
    return {"publicKey": 123, "exponent": 17, "token": "fixture-tuya-token"}


@pytest.mark.parametrize(("phone_code", "expected"), [(44, "44"), (None, "31")])
def test_login_uses_synthetic_credentials_then_stores_validated_session(login_fixture, phone_code, expected):
    obj, post, exchange, encrypt = login_fixture
    post.return_value = account(phone_code)
    exchange.side_effect = [token(), region()]
    assert not obj.logged_in
    asyncio.run(obj.login())
    assert obj.logged_in
    assert obj._endpoint == "https://region.tuyaeu.com"
    assert obj._sid == "fixture-sid"
    assert obj._eufy_uid == "123"
    assert obj._eufy_token == "fixture-account-token"
    url = urlsplit(post.await_args.args[0])
    assert (url.hostname, url.path) == ("home-api.eufylife.com", "/v1/user/email/login")
    credentials = json.loads(post.await_args.kwargs["data"])
    assert (credentials["email"], credentials["password"]) == (EMAIL, PASSWORD)
    encrypt.assert_called_once_with("eh-123", "123", "17")
    assert exchange.await_args_list == [
        call("tuya.m.user.uid.token.create", {"uid": "eh-123", "countryCode": expected}),
        call("tuya.m.user.uid.password.login.reg", {
            "uid": "eh-123", "createGroup": True, "ifencrypt": 1,
            "passwd": "fixture-encrypted-value", "countryCode": expected,
            "options": '{"group": 1}', "token": "fixture-tuya-token",
        }),
    ]


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        ([], "no regional endpoint"),
        (region(url=None), "no regional endpoint"),
        (region(url="http://region.tuyaeu.com"), "Invalid Clean Tuya regional endpoint"),
        (region(url="https://fixture.invalid"), "Invalid Clean Tuya regional endpoint"),
        (region(sid=""), "returned no session"),
        (region(sid=5), "returned no session"),
    ],
)
def test_login_refuses_invalid_endpoint_or_session(login_fixture, reply, message):
    obj, _, exchange, _ = login_fixture
    exchange.side_effect = [token(), reply]
    with pytest.raises(EufyCleanAuthError, match=message):
        asyncio.run(obj.login())
    assert not obj.logged_in
    assert obj._sid == ""


@pytest.mark.parametrize(
    ("replies", "expected_calls", "expected_login", "error"),
    [
        ([EufyCleanError("SESSION expired"), {"8": 91}], 2, 1, None),
        ([EufyCleanError("SESSION expired"), EufyCleanError("SESSION expired again")], 2, 1, "again"),
        ([EufyCleanError("permission denied")], 1, 0, "permission denied"),
    ],
)
def test_fetch_reauthenticates_at_most_once_on_session_expiry(
    offline_client, monkeypatch, replies, expected_calls, expected_login, error
):
    obj, _ = offline_client
    obj._sid = "old-session"
    obj._clean_uid = "eh-fixture"

    async def relogin():
        assert obj._sid == ""
        obj._sid = "replacement-session"

    login = AsyncMock(side_effect=relogin)
    exchange = AsyncMock(side_effect=replies)
    monkeypatch.setattr(obj, "login", login)
    monkeypatch.setattr(obj, "_call_tuya", exchange)
    if error:
        with pytest.raises(EufyCleanError, match=error):
            asyncio.run(obj.fetch_dps("mower"))
    else:
        assert asyncio.run(obj.fetch_dps("mower")) == {8: 91}
    assert login.await_count == expected_login
    assert exchange.await_args_list == [
        call("tuya.m.device.dp.get", {"devId": "mower"}, version="1.0", gid=None),
    ] * expected_calls


def logged_in(obj):
    obj._sid = "fixture-sid"
    obj._clean_uid = "eh-fixture"
    obj._eufy_token = "fixture-account-token"
    obj._eufy_uid = "fixture-user"


@pytest.mark.parametrize("first_result", ["http-error", "non-list", "no-matches"])
def test_home_discovery_falls_through_to_second_endpoint(offline_client, first_result):
    obj, http = offline_client
    logged_in(obj)
    first, first_json = response(
        403 if first_result == "http-error" else 200,
        [{"device_model": "different", "id": "ignored"}] if first_result == "no-matches" else "invalid",
    )
    second, json_again = response(200, {
        "devices": [
            None,
            {"device_model": "other", "id": "other"},
            {"device_model": "T2880"},
            {"product": {"product_code": "T2880"}, "id": "main", "alias_name": "Garden", "sw_version": "1.2"},
            {"product": "invalid-shape", "product_code": "T2880", "device_sn": "side"},
        ],
    })
    http.get.side_effect = [first, second]
    assert asyncio.run(obj.discover_e15_devices()) == [
        E15DeviceInfo("main", "Garden", firmware_version="1.2"),
        E15DeviceInfo("side", "Eufy Lawn Mower E15"),
    ]
    assert http.get.call_count == 2
    for invocation in http.get.call_args_list:
        assert invocation.kwargs["allow_redirects"] is False
        assert invocation.kwargs["timeout"].total == 15
        assert invocation.kwargs["headers"]["token"] == "fixture-account-token"
    assert first_json.await_count == (0 if first_result == "http-error" else 1)
    json_again.assert_awaited_once_with(content_type=None)
    http.post.assert_not_called()


def test_discovery_fallback_retries_group_list_and_merges_unique_mowers(offline_client, monkeypatch):
    obj, http = offline_client
    logged_in(obj)
    http.get.side_effect = [OSError("fixture GET failed"), response(200, {"items": []})[0]]
    call_tuya = AsyncMock(side_effect=[
        EufyCleanError("fixture location endpoint unavailable"),
        [None, {}, {"groupId": "1"}, {"groupId": 1}, {"groupId": 2}, {"groupId": 3}],
        [
            {"devId": "mower-1", "productId": TUYA_PRODUCT_ID_E15, "name": "Garden", "isOnline": False},
            {},
        ],
        EufyCleanError("fixture group unavailable"),
        {"not": "an array"},
        [None, {"devId": "mower-1", "productId": TUYA_PRODUCT_ID_E15}, {"devId": "T2880-shared"}],
    ])
    monkeypatch.setattr(obj, "_call_authed", call_tuya)
    assert asyncio.run(obj.discover_e15_devices()) == [
        E15DeviceInfo("mower-1", "Garden", online=False),
        E15DeviceInfo("T2880-shared", "Eufy Lawn Mower E15"),
    ]
    assert call_tuya.await_args_list == [
        call("tuya.m.location.list", {}, version="1.0"),
        call("tuya.m.location.list", {}, version="2.1"),
        call("tuya.m.my.group.device.list", {}, version="1.0", gid=1),
        call("tuya.m.my.group.device.list", {}, version="1.0", gid=2),
        call("tuya.m.my.group.device.list", {}, version="1.0", gid=3),
        call("tuya.m.my.shared.device.list", {}, version="1.0"),
    ]


@pytest.mark.parametrize("shared", [{"not": "a list"}, EufyCleanError("fixture unavailable")])
def test_discovery_warns_when_no_mower_can_be_identified(offline_client, monkeypatch, caplog, shared):
    obj, http = offline_client
    obj._sid = "fixture-sid"
    obj._clean_uid = "eh-fixture"
    call_tuya = AsyncMock(side_effect=[{}, [], shared])
    monkeypatch.setattr(obj, "_call_authed", call_tuya)
    assert asyncio.run(obj.discover_e15_devices()) == []
    assert call_tuya.await_count == 3
    assert "found 0 matching devices" in caplog.text
    http.get.assert_not_called()


@pytest.mark.parametrize(
    ("action", "expected_dps"),
    [("start", {"1": True}), ("pause", {"2": True}), ("resume", {"2": False}), ("dock", {"1": False})],
)
def test_mower_commands_send_documented_dp_payloads(offline_client, monkeypatch, action, expected_dps):
    obj, _ = offline_client
    obj._clean_uid = "eh-fixture"
    call_tuya = AsyncMock(return_value=False)
    monkeypatch.setattr(obj, "_call_authed", call_tuya)
    with pytest.raises(EufyCleanError, match="rejected"):
        asyncio.run(obj.send_command("fixture-mower", action))
    call_tuya.assert_awaited_once_with("tuya.m.device.dp.publish", {
        "devId": "fixture-mower", "gwId": "fixture-mower", "uid": "eh-fixture",
        "dps": expected_dps,
    })


@pytest.mark.parametrize("nonfinite", [float("inf"), float("-inf")])
def test_bad_battery_report_cannot_discard_valid_cut_height(nonfinite: float) -> None:
    state = E15State("mower", "Garden", battery=72, cut_height=45)
    dps = protocol.parse_tuya_dps({"8": nonfinite, "110": 52})

    state.apply_dps(dps)

    assert state.battery == 72
    assert state.cut_height == 52


@pytest.mark.parametrize("unusable", ["unknown", "", 2])
def test_unusable_setting_report_does_not_replace_a_known_boolean(unusable: str | int) -> None:
    state = E15State("mower", "Garden", battery=72, rain_auto_return=True)
    state.apply_dps(
        protocol.parse_tuya_dps({
            str(protocol.DP_RAIN_AUTO_RETURN): unusable,
            str(protocol.DP_BATTERY): 70,
        })
    )
    assert state.rain_auto_return is True
    assert state.battery == 70

    state.apply_dps({protocol.DP_RAIN_AUTO_RETURN: "FALSE"})
    assert state.rain_auto_return is False
