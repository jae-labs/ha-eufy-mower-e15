"""Sensor platform for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    DEGREE,
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfTime,
)

from .api.client import E15State
from .entity import EufyE15Entity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EufyE15ConfigEntry
    from .coordinator import EufyE15Coordinator


@dataclass(frozen=True, kw_only=True)
class E15SensorDescription(SensorEntityDescription):
    """Describes a Eufy Lawn Mower E15 sensor."""

    value_fn: Callable[[E15State], Any]


SENSORS: tuple[E15SensorDescription, ...] = (
    E15SensorDescription(
        key="battery",
        name="Battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.battery,
    ),
    E15SensorDescription(
        key="cut_height",
        name="Cut height",
        native_unit_of_measurement=UnitOfLength.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:grass",
        value_fn=lambda s: s.cut_height,
    ),
    E15SensorDescription(
        key="wifi_signal",
        name="Wi-Fi signal",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:wifi",
        value_fn=lambda s: s.wifi_signal,
    ),
    E15SensorDescription(
        key="network",
        name="Network",
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:access-point-network",
        value_fn=lambda s: s.network,
    ),
    E15SensorDescription(
        key="volume",
        name="Speaker volume",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:volume-high",
        value_fn=lambda s: s.volume,
    ),
    E15SensorDescription(
        key="blade_used_time",
        name="Blade used time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:saw-blade",
        value_fn=lambda s: s.blade_used_time,
    ),
    E15SensorDescription(
        key="station_used_time",
        name="Station used time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:home-clock",
        value_fn=lambda s: s.station_used_time,
    ),
    E15SensorDescription(
        key="work_angle",
        name="Work angle",
        native_unit_of_measurement=DEGREE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:angle-acute",
        value_fn=lambda s: s.work_angle,
    ),
    E15SensorDescription(
        key="edge_distance",
        name="Edge distance",
        native_unit_of_measurement=UnitOfLength.MILLIMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:arrow-expand-horizontal",
        value_fn=lambda s: s.edge_distance,
    ),
    E15SensorDescription(
        key="map_save_progress",
        name="Map save progress",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        icon="mdi:map-clock",
        value_fn=lambda s: s.map_save_progress,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EufyE15ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Eufy Lawn Mower E15 sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        EufyE15Sensor(coordinator, dev_id, desc)
        for dev_id in (coordinator.data or {})
        for desc in SENSORS
    )


class EufyE15Sensor(EufyE15Entity, SensorEntity):
    """Sensor entity backed by an E15State attribute."""

    entity_description: E15SensorDescription

    def __init__(
        self,
        coordinator: EufyE15Coordinator,
        dev_id: str,
        description: E15SensorDescription,
    ) -> None:
        super().__init__(coordinator, dev_id)
        self.entity_description = description
        self._attr_unique_id = f"{dev_id}_{description.key}"

    @property
    def native_value(self) -> Any:
        """Return the sensor value."""
        state = self.e15
        return self.entity_description.value_fn(state) if state else None
