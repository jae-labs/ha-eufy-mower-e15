"""Small Home Assistant API doubles for deterministic unit tests, not HA emulation."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from types import ModuleType, SimpleNamespace
from typing import ClassVar


class ConfigEntry[T]:
    pass


class ConfigFlow:
    domain: ClassVar[str]

    def __init_subclass__(cls, *, domain: str) -> None:
        super().__init_subclass__()
        cls.domain = domain

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_abort(self, **kwargs):
        return {"type": "abort", **kwargs}


class HomeAssistantError(Exception):
    pass


class ConfigEntryAuthFailed(HomeAssistantError):
    pass


class ConfigEntryNotReady(HomeAssistantError):
    pass


class UpdateFailed(HomeAssistantError):
    pass


class DataUpdateCoordinator[T]:
    def __init__(self, hass, logger, *, name, update_interval):
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_interval = update_interval
        self.data = None
        self.last_update_success = True


class CoordinatorEntity[T]:
    def __init__(self, coordinator):
        self.coordinator = coordinator

    @property
    def available(self):
        return self.coordinator.last_update_success

    @property
    def unique_id(self):
        return self._attr_unique_id


@dataclass(frozen=True, kw_only=True)
class EntityDescription:
    key: str
    name: str
    icon: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    native_unit_of_measurement: str | None = None
    entity_category: str | None = None


def _module(name: str, **attributes) -> None:
    parent, _, child = name.rpartition(".")
    if parent and parent not in sys.modules:
        _module(parent)
    module = ModuleType(name)
    module.__dict__.update(attributes)
    module.__path__ = []
    sys.modules[name] = module
    if parent:
        setattr(sys.modules[parent], child, module)


def install() -> None:
    _module(
        "homeassistant.config_entries",
        ConfigEntry=ConfigEntry,
        ConfigFlow=ConfigFlow,
        ConfigFlowResult=dict,
    )
    _module("homeassistant.core", HomeAssistant=object)
    _module(
        "homeassistant.const",
        CONF_EMAIL="email",
        CONF_PASSWORD="password",
        DEGREE="°",
        PERCENTAGE="%",
        EntityCategory=SimpleNamespace(DIAGNOSTIC="diagnostic"),
        UnitOfLength=SimpleNamespace(MILLIMETERS="mm"),
        UnitOfTime=SimpleNamespace(MINUTES="min"),
    )
    _module(
        "homeassistant.exceptions",
        ConfigEntryAuthFailed=ConfigEntryAuthFailed,
        ConfigEntryNotReady=ConfigEntryNotReady,
        HomeAssistantError=HomeAssistantError,
    )
    _module("homeassistant.helpers.aiohttp_client", async_get_clientsession=lambda hass: hass.session)
    _module("homeassistant.helpers.device_registry", DeviceInfo=dict)
    _module(
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=DataUpdateCoordinator,
        CoordinatorEntity=CoordinatorEntity,
        UpdateFailed=UpdateFailed,
    )
    _module(
        "homeassistant.components.sensor",
        SensorDeviceClass=SimpleNamespace(BATTERY="battery", DURATION="duration"),
        SensorEntity=type("SensorEntity", (), {}),
        SensorEntityDescription=EntityDescription,
        SensorStateClass=SimpleNamespace(MEASUREMENT="measurement", TOTAL_INCREASING="total"),
    )
    _module(
        "homeassistant.components.binary_sensor",
        BinarySensorEntity=type("BinarySensorEntity", (), {}),
        BinarySensorEntityDescription=EntityDescription,
    )
    _module(
        "homeassistant.components.button",
        ButtonEntity=type("ButtonEntity", (), {}),
        ButtonEntityDescription=EntityDescription,
    )
    _module(
        "voluptuous",
        Schema=lambda fields: SimpleNamespace(schema=fields),
        Required=lambda key: key,
        Optional=lambda key, *, default: key,
    )
