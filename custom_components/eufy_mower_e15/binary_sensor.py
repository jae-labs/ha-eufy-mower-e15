"""Binary sensor platform for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory

from .api.client import E15State
from .entity import EufyE15Entity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EufyE15ConfigEntry
    from .coordinator import EufyE15Coordinator


@dataclass(frozen=True, kw_only=True)
class E15BinarySensorDescription(BinarySensorEntityDescription):
    """Describes a Eufy Lawn Mower E15 binary sensor."""

    value_fn: Callable[[E15State], bool | None]


BINARY_SENSORS: tuple[E15BinarySensorDescription, ...] = (
    E15BinarySensorDescription(
        key="child_lock",
        name="Child lock",
        icon="mdi:lock-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.child_lock,
    ),
    E15BinarySensorDescription(
        key="rain_auto_return",
        name="Rain auto-return",
        icon="mdi:weather-rainy",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.rain_auto_return,
    ),
    E15BinarySensorDescription(
        key="edge_trim",
        name="Edge trim",
        icon="mdi:content-cut",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.edge_trim,
    ),
    E15BinarySensorDescription(
        key="work_angle_enabled",
        name="Fixed mowing angle",
        icon="mdi:angle-acute",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.work_angle_enabled,
    ),
    E15BinarySensorDescription(
        key="smart_no_go_zones",
        name="Smart no-go zones",
        icon="mdi:cancel",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.smart_no_go_zones,
    ),
    E15BinarySensorDescription(
        key="bird_view_capture",
        name="Bird's-eye view capture",
        icon="mdi:camera-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.bird_view_capture,
    ),
    E15BinarySensorDescription(
        key="cellular_enabled",
        name="Cellular enabled",
        icon="mdi:signal-cellular-3",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.cellular_enabled,
    ),
    E15BinarySensorDescription(
        key="gps_anti_theft",
        name="GPS anti-theft",
        icon="mdi:shield-lock-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.gps_anti_theft,
    ),
    E15BinarySensorDescription(
        key="sparse_lawn_optimization",
        name="Sparse lawn optimization",
        icon="mdi:sprout",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.sparse_lawn_optimization,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EufyE15ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Eufy Lawn Mower E15 binary sensor entities."""
    coordinator = entry.runtime_data
    async_add_entities(
        EufyE15BinarySensor(coordinator, dev_id, desc)
        for dev_id in (coordinator.data or {})
        for desc in BINARY_SENSORS
    )


class EufyE15BinarySensor(EufyE15Entity, BinarySensorEntity):
    """Binary sensor backed by an E15State boolean attribute."""

    entity_description: E15BinarySensorDescription

    def __init__(
        self,
        coordinator: EufyE15Coordinator,
        dev_id: str,
        description: E15BinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, dev_id)
        self.entity_description = description
        self._attr_unique_id = f"{dev_id}_{description.key}"

    @property
    def is_on(self) -> bool | None:
        """Return the boolean state."""
        state = self.e15
        return self.entity_description.value_fn(state) if state else None
