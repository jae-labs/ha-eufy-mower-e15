"""Exercise the HA entrypoint, flow, coordinator, and platforms without devices."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, sentinel

import pytest
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components import eufy_mower_e15 as integration
from custom_components.eufy_mower_e15 import binary_sensor, button, config_flow, sensor
from custom_components.eufy_mower_e15.api.client import (
    E15DeviceInfo,
    E15State,
    EufyCleanAuthError,
    EufyCleanError,
)
from custom_components.eufy_mower_e15.coordinator import EufyE15Coordinator

EMAIL = "Device.Owner@example.invalid"
PASSWORD = "fixture-password"
PLATFORMS = ("sensor", "binary_sensor", "button")


@pytest.mark.parametrize("configured_device", [None, "", "mower-1"])
def test_entry_setup_and_unload(monkeypatch, configured_device) -> None:
    config_entries = SimpleNamespace(
        async_forward_entry_setups=AsyncMock(),
        async_unload_platforms=AsyncMock(side_effect=[True, False]),
    )
    hass = SimpleNamespace(session=sentinel.session, config_entries=config_entries)
    data = {"email": EMAIL, "password": PASSWORD}
    if configured_device is not None:
        data["device_id"] = configured_device
    entry = SimpleNamespace(data=data, runtime_data=None)
    client = SimpleNamespace(login=AsyncMock())
    create_client = Mock(return_value=client)
    coordinator = SimpleNamespace(async_config_entry_first_refresh=AsyncMock())
    create_coordinator = Mock(return_value=coordinator)
    monkeypatch.setattr(integration, "CleanTuyaClient", create_client)
    monkeypatch.setattr(integration, "EufyE15Coordinator", create_coordinator)

    async def forward(given_entry, platforms):
        assert given_entry is entry
        assert platforms == PLATFORMS
        assert entry.runtime_data is coordinator
        coordinator.async_config_entry_first_refresh.assert_awaited_once()

    config_entries.async_forward_entry_setups.side_effect = forward
    assert asyncio.run(integration.async_setup_entry(hass, entry)) is True
    create_client.assert_called_once_with(session=sentinel.session, email=EMAIL, password=PASSWORD)
    client.login.assert_awaited_once_with()
    create_coordinator.assert_called_once_with(
        hass, entry, client, configured_dev_id=configured_device or None
    )
    config_entries.async_forward_entry_setups.assert_awaited_once_with(entry, PLATFORMS)
    assert asyncio.run(integration.async_unload_entry(hass, entry)) is True
    assert asyncio.run(integration.async_unload_entry(hass, entry)) is False
    assert config_entries.async_unload_platforms.await_args_list == [call(entry, PLATFORMS)] * 2


@pytest.mark.parametrize(
    ("error", "mapped"),
    [(EufyCleanAuthError("fixture auth error"), ConfigEntryAuthFailed),
     (EufyCleanError("fixture network error"), ConfigEntryNotReady)],
)
def test_entry_login_failure_does_not_finish_setup(monkeypatch, error, mapped) -> None:
    forward = AsyncMock()
    hass = SimpleNamespace(
        session=sentinel.session, config_entries=SimpleNamespace(async_forward_entry_setups=forward)
    )
    entry = SimpleNamespace(data={"email": EMAIL, "password": PASSWORD}, runtime_data=None)
    create_coordinator = Mock()
    monkeypatch.setattr(
        integration, "CleanTuyaClient", Mock(return_value=SimpleNamespace(login=AsyncMock(side_effect=error)))
    )
    monkeypatch.setattr(integration, "EufyE15Coordinator", create_coordinator)
    with pytest.raises(mapped, match=str(error)) as raised:
        asyncio.run(integration.async_setup_entry(hass, entry))
    assert raised.value.__cause__ is error
    assert entry.runtime_data is None
    create_coordinator.assert_not_called()
    forward.assert_not_awaited()


@pytest.fixture
def flow_with_client(monkeypatch):
    client = SimpleNamespace(login=AsyncMock(), fetch_dps=AsyncMock(), discover_e15_devices=AsyncMock())
    create_client = Mock(return_value=client)
    monkeypatch.setattr(config_flow, "CleanTuyaClient", create_client)
    flow = config_flow.EufyE15ConfigFlow()
    flow.hass = SimpleNamespace(
        session=sentinel.session,
        config_entries=SimpleNamespace(async_get_entry=Mock(return_value=sentinel.entry)),
    )
    flow.context = {"entry_id": "entry-1"}
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    flow.async_update_reload_and_abort = Mock(return_value=sentinel.reloaded)
    return flow, client, create_client


@pytest.mark.parametrize(
    ("entered_id", "names", "title"),
    [
        ("  mower-1  ", [], "Eufy Lawn Mower E15"),
        ("  ", ["Back garden"], "Back garden"),
        (None, ["Back garden", "Front garden"], f"Eufy Lawn Mower E15 ({EMAIL})"),
    ],
)
def test_user_setup_validates_manual_id_or_discovers_devices(
    flow_with_client, entered_id, names, title
) -> None:
    flow, client, create_client = flow_with_client
    client.discover_e15_devices.return_value = [
        E15DeviceInfo(f"device-{index}", name) for index, name in enumerate(names)
    ]
    user_input = {"email": f" {EMAIL}  ", "password": PASSWORD}
    if entered_id is not None:
        user_input["device_id"] = entered_id
    result = asyncio.run(flow.async_step_user(user_input))

    data = {"email": EMAIL, "password": PASSWORD}
    if entered_id and entered_id.strip():
        data["device_id"] = "mower-1"
        client.fetch_dps.assert_awaited_once_with("mower-1")
        client.discover_e15_devices.assert_not_awaited()
    else:
        client.discover_e15_devices.assert_awaited_once_with()
        client.fetch_dps.assert_not_awaited()
    assert result == {"type": "create_entry", "title": title, "data": data}
    create_client.assert_called_once_with(session=sentinel.session, email=EMAIL, password=PASSWORD)
    client.login.assert_awaited_once_with()
    flow.async_set_unique_id.assert_awaited_once_with(EMAIL.lower())
    flow._abort_if_unique_id_configured.assert_called_once_with()


def _assert_bundled_english_feedback(category: str, key: str) -> None:
    # Custom integrations ship the runtime translations separately from strings.json.
    translations = Path(config_flow.__file__).with_name("translations") / "en.json"
    config = json.loads(translations.read_text(encoding="utf-8"))["config"]
    message = config[category].get(key)
    assert isinstance(message, str) and message.strip(), f"Missing English config.{category}.{key}"


def test_user_form_and_empty_discovery(flow_with_client) -> None:
    flow, client, create_client = flow_with_client
    first = asyncio.run(flow.async_step_user())
    assert first["type"] == "form" and first["step_id"] == "user" and first["errors"] == {}
    assert set(first["data_schema"].schema) == {"email", "password", "device_id"}
    create_client.assert_not_called()
    client.discover_e15_devices.return_value = []
    result = asyncio.run(flow.async_step_user({"email": EMAIL, "password": PASSWORD}))
    assert result == {"type": "abort", "reason": "no_e15_found"}
    _assert_bundled_english_feedback("abort", result["reason"])
    flow.async_set_unique_id.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "expected"),
    [(EufyCleanAuthError("fixture auth error"), "invalid_auth"),
     (EufyCleanError("fixture network error"), "cannot_connect"),
     (RuntimeError("fixture unexpected error"), "unknown")],
)
def test_user_and_reauth_surface_the_right_failure(flow_with_client, error, expected) -> None:
    flow, client, _ = flow_with_client
    client.login.side_effect = error
    initial = asyncio.run(flow.async_step_user({"email": EMAIL, "password": PASSWORD}))
    assert initial["step_id"] == "user"
    assert initial["errors"] == {"base": expected}
    flow.async_set_unique_id.assert_not_awaited()
    client.discover_e15_devices.assert_not_awaited()
    asyncio.run(flow.async_step_reauth({"email": EMAIL}))
    retry = asyncio.run(flow.async_step_reauth_confirm({"password": PASSWORD}))
    assert retry["step_id"] == "reauth_confirm"
    assert retry["errors"] == {"base": expected}
    _assert_bundled_english_feedback("error", retry["errors"]["base"])
    flow.async_update_reload_and_abort.assert_not_called()


def test_reauth_updates_only_password_after_login(flow_with_client) -> None:
    flow, client, create_client = flow_with_client
    form = asyncio.run(flow.async_step_reauth({"email": EMAIL}))
    flow.hass.config_entries.async_get_entry.assert_called_once_with("entry-1")
    assert form["step_id"] == "reauth_confirm"
    assert form["description_placeholders"] == {"email": EMAIL}
    assert set(form["data_schema"].schema) == {"password"}
    create_client.assert_not_called()
    assert asyncio.run(flow.async_step_reauth_confirm({"password": PASSWORD})) is sentinel.reloaded
    create_client.assert_called_once_with(session=sentinel.session, email=EMAIL, password=PASSWORD)
    client.login.assert_awaited_once_with()
    flow.async_update_reload_and_abort.assert_called_once_with(
        sentinel.entry, data_updates={"password": PASSWORD}
    )


def test_reauth_without_existing_entry_does_not_submit(flow_with_client) -> None:
    flow, _, create_client = flow_with_client
    flow.hass.config_entries.async_get_entry.return_value = None
    asyncio.run(flow.async_step_reauth({}))
    result = asyncio.run(flow.async_step_reauth_confirm({"password": PASSWORD}))
    assert result["errors"] == {}
    assert result["description_placeholders"] == {"email": ""}
    create_client.assert_not_called()


@pytest.fixture
def coordinator_with_client():
    client = SimpleNamespace(
        discover_e15_devices=AsyncMock(), fetch_dps=AsyncMock(), send_command=AsyncMock(),
    )
    obj = EufyE15Coordinator(sentinel.hass, sentinel.entry, client)
    obj.async_request_refresh = AsyncMock()
    return obj, client


def test_coordinator_discovers_once_and_preserves_partial_state(coordinator_with_client) -> None:
    obj, client = coordinator_with_client
    assert obj.update_interval == timedelta(seconds=60)
    assert obj.config_entry is sentinel.entry
    client.discover_e15_devices.return_value = [E15DeviceInfo("mower-1", "Garden", firmware_version="1.2")]
    client.fetch_dps.side_effect = [{8: 60, 110: 52}, {}, {8: 20}]
    first = asyncio.run(obj._async_update_data())
    obj.data = first
    state = first["mower-1"]
    assert (state.name, state.firmware_version, state.battery, state.cut_height) == ("Garden", "1.2", 60, 52)
    state.available = False
    second = asyncio.run(obj._async_update_data())
    assert second["mower-1"] is state
    assert (state.available, state.battery, state.cut_height) == (True, 60, 52)
    third = asyncio.run(obj._async_update_data())
    assert third["mower-1"] is state
    assert (state.battery, state.cut_height) == (20, 52)
    client.discover_e15_devices.assert_awaited_once_with()
    assert client.fetch_dps.await_args_list == [call("mower-1")] * 3


def test_coordinator_keeps_partial_updates_separate_for_two_mowers(coordinator_with_client) -> None:
    obj, client = coordinator_with_client
    client.discover_e15_devices.return_value = [
        E15DeviceInfo("mower-1", "Front"), E15DeviceInfo("mower-2", "Back"),
    ]
    responses = {"mower-1": {8: 60, 110: 52}, "mower-2": {8: 80, 110: 40}}

    async def fetch(dev_id):
        return responses[dev_id]

    client.fetch_dps.side_effect = fetch
    first = asyncio.run(obj._async_update_data())
    assert set(first) == {"mower-1", "mower-2"}
    assert (first["mower-1"].battery, first["mower-1"].cut_height) == (60, 52)
    assert (first["mower-2"].battery, first["mower-2"].cut_height) == (80, 40)
    obj.data = first
    responses = {"mower-1": {8: 20}, "mower-2": {}}
    second = asyncio.run(obj._async_update_data())
    assert set(second) == {"mower-1", "mower-2"}
    assert (second["mower-1"].battery, second["mower-1"].cut_height) == (20, 52)
    assert (second["mower-2"].battery, second["mower-2"].cut_height) == (80, 40)
    assert client.fetch_dps.await_args_list == [call("mower-1"), call("mower-2")] * 2


def test_coordinator_uses_configured_device_without_discovery(coordinator_with_client) -> None:
    _, client = coordinator_with_client
    obj = EufyE15Coordinator(sentinel.hass, sentinel.entry, client, configured_dev_id="manual")
    client.fetch_dps.return_value = {8: 88}
    result = asyncio.run(obj._async_update_data())
    assert result["manual"].name == "Eufy Lawn Mower E15"
    assert result["manual"].battery == 88
    client.discover_e15_devices.assert_not_awaited()
    client.fetch_dps.assert_awaited_once_with("manual")


@pytest.mark.parametrize(
    ("error", "mapped", "message"),
    [
        (None, UpdateFailed, "No Eufy Lawn Mower E15"),
        (EufyCleanAuthError("fixture expired auth"), ConfigEntryAuthFailed, "fixture expired auth"),
        (EufyCleanError("fixture unresponsive"), UpdateFailed, "fixture unresponsive"),
    ],
)
def test_coordinator_maps_discovery_failures(coordinator_with_client, error, mapped, message) -> None:
    obj, client = coordinator_with_client
    client.discover_e15_devices.return_value = []
    client.discover_e15_devices.side_effect = error
    with pytest.raises(mapped, match=message) as raised:
        asyncio.run(obj._async_update_data())
    assert raised.value.__cause__ is error
    client.fetch_dps.assert_not_awaited()


def test_coordinator_refreshes_only_after_successful_command(coordinator_with_client) -> None:
    obj, client = coordinator_with_client
    failed = EufyCleanError("fixture command rejected")
    client.send_command.side_effect = [failed, None]
    with pytest.raises(HomeAssistantError, match=str(failed)) as raised:
        asyncio.run(obj.async_send_command("mower-1", "dock"))
    assert raised.value.__cause__ is failed
    obj.async_request_refresh.assert_not_awaited()
    asyncio.run(obj.async_send_command("mower-1", "pause"))
    assert client.send_command.await_args_list == [call("mower-1", "dock"), call("mower-1", "pause")]
    obj.async_request_refresh.assert_awaited_once_with()


def test_entity_platforms_expose_state_availability_and_commands(coordinator_with_client) -> None:
    obj, client = coordinator_with_client
    state = E15State("mower-1", "Garden", firmware_version="1.2")
    expected = {
        "battery": 75, "cut_height": 52, "wifi_signal": 70, "network": "Wifi",
        "volume": 30, "blade_used_time": 42, "station_used_time": 16, "work_angle": -3,
        "edge_distance": 20, "map_save_progress": 66,
    }
    flags = {
        "child_lock": True, "rain_auto_return": False, "edge_trim": True,
        "work_angle_enabled": True, "smart_no_go_zones": False, "bird_view_capture": True,
        "cellular_enabled": False, "gps_anti_theft": True, "sparse_lawn_optimization": False,
    }
    for key, value in (expected | flags).items():
        setattr(state, key, value)
    obj.data = {"mower-1": state, "mower-2": E15State("mower-2", "Front")}
    entry = SimpleNamespace(runtime_data=obj)

    def collect(platform):
        entities = []
        asyncio.run(platform.async_setup_entry(sentinel.hass, entry, entities.extend))
        return entities

    sensors = collect(sensor)
    binaries = collect(binary_sensor)
    buttons = collect(button)
    assert (len(sensors), len(binaries), len(buttons)) == (20, 18, 8)
    for entities, attr, wanted in ((sensors, "native_value", expected), (binaries, "is_on", flags)):
        assert {
            e.unique_id.removeprefix("mower-1_"): getattr(e, attr)
            for e in entities if e.unique_id.startswith("mower-1_")
        } == wanted
    battery = next(e for e in sensors if e.unique_id == "mower-1_battery")
    child_lock = next(e for e in binaries if e.unique_id == "mower-1_child_lock")
    assert battery.available
    assert battery.device_info == {
        "identifiers": {("eufy_mower_e15", "mower-1")}, "manufacturer": "eufy",
        "model": "Lawn Mower E15 (T2880)", "name": "Garden",
        "sw_version": "1.2", "serial_number": "mower-1",
    }
    obj.last_update_success = False
    assert not battery.available
    obj.last_update_success = True
    state.available = False
    assert not battery.available
    for action_button in buttons[:4]:
        asyncio.run(action_button.async_press())
    assert client.send_command.await_args_list == [
        call("mower-1", "start"), call("mower-1", "pause"),
        call("mower-1", "resume"), call("mower-1", "dock"),
    ]
    assert obj.async_request_refresh.await_count == 4

    obj.data = None
    assert battery.native_value is None
    assert child_lock.is_on is None
    assert not battery.available
    assert battery.device_info["name"] == "Eufy Lawn Mower E15"
    assert battery.device_info["sw_version"] is None
    assert all(not collect(platform) for platform in (sensor, binary_sensor, button))


def test_partial_entity_readings_distinguish_unknown_from_zero_and_off(coordinator_with_client) -> None:
    obj, _ = coordinator_with_client
    dev_id = "mower-1"
    battery = sensor.EufyE15Sensor(
        obj, dev_id, next(desc for desc in sensor.SENSORS if desc.key == "battery")
    )
    rain_return = binary_sensor.EufyE15BinarySensor(
        obj, dev_id, next(desc for desc in binary_sensor.BINARY_SENSORS if desc.key == "rain_auto_return")
    )

    obj.data = {dev_id: E15State(dev_id, "Garden", cut_height=45)}
    assert battery.available
    assert rain_return.available
    assert battery.native_value is None
    assert rain_return.is_on is None

    obj.data = {dev_id: E15State(dev_id, "Garden", battery=0, rain_auto_return=False)}
    assert battery.available
    assert rain_return.available
    assert battery.native_value == 0
    assert rain_return.is_on is False

    obj.last_update_success = False
    assert not battery.available
    assert not rain_return.available

    obj.data = {dev_id: E15State(dev_id, "Garden", battery=46, rain_auto_return=True)}
    obj.last_update_success = True
    assert battery.available
    assert rain_return.available
    assert battery.native_value == 46
    assert rain_return.is_on is True


def test_registered_sensors_publish_units_and_statistics(
    coordinator_with_client,
) -> None:
    obj, _ = coordinator_with_client
    dev_id = "mower-1"
    obj.data = {
        dev_id: E15State(
            dev_id, "Garden", battery=37, blade_used_time=120, station_used_time=200,
            cut_height=45, edge_distance=25, work_angle=-12,
        )
    }
    entities = []
    asyncio.run(sensor.async_setup_entry(sentinel.hass, SimpleNamespace(runtime_data=obj), entities.extend))

    # Home Assistant uses the registered entity's description for units and statistics.
    duration_total = (
        sensor.SensorDeviceClass.DURATION,
        sensor.UnitOfTime.MINUTES,
        sensor.SensorStateClass.TOTAL_INCREASING,
    )
    expected = {
        "mower-1_blade_used_time": (120, *duration_total),
        "mower-1_station_used_time": (200, *duration_total),
        "mower-1_battery": (
            37, sensor.SensorDeviceClass.BATTERY, sensor.PERCENTAGE, sensor.SensorStateClass.MEASUREMENT,
        ),
    }
    assert {
        entity.unique_id: (
            entity.native_value,
            entity.entity_description.device_class,
            entity.entity_description.native_unit_of_measurement,
            entity.entity_description.state_class,
        )
        for entity in entities
        if entity.unique_id in expected
    } == expected

    geometry = {
        "mower-1_cut_height": (45, "mm"),
        "mower-1_edge_distance": (25, "mm"),
        "mower-1_work_angle": (-12, "°"),
    }
    assert {
        entity.unique_id: (entity.native_value, entity.entity_description.native_unit_of_measurement)
        for entity in entities
        if entity.unique_id in geometry
    } == geometry


def test_registered_sensors_do_not_use_another_mowers_reading(coordinator_with_client) -> None:
    obj, _ = coordinator_with_client
    obj.data = {
        "mower-1": E15State("mower-1", "Garden", battery=32),
        "mower-2": E15State("mower-2", "Front", battery=78),
    }
    entities = []
    asyncio.run(sensor.async_setup_entry(sentinel.hass, SimpleNamespace(runtime_data=obj), entities.extend))
    sensors = {entity.unique_id: entity for entity in entities}
    garden = sensors["mower-1_battery"]
    front = sensors["mower-2_battery"]
    assert garden.available and garden.native_value == 32
    assert front.available and front.native_value == 78
    assert {
        entity.unique_id: (entity.device_info["identifiers"], entity.device_info["name"])
        for entity in (garden, front)
    } == {
        "mower-1_battery": ({("eufy_mower_e15", "mower-1")}, "Garden"),
        "mower-2_battery": ({("eufy_mower_e15", "mower-2")}, "Front"),
    }

    obj.data = {"mower-2": E15State("mower-2", "Front", battery=61)}

    assert not garden.available
    assert garden.native_value is None
    assert front.available and front.native_value == 61
