"""Base entity for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api.client import E15State
from .const import DOMAIN, MODEL_E15
from .coordinator import EufyE15Coordinator


class EufyE15Entity(CoordinatorEntity[EufyE15Coordinator]):
    """Shared base entity bound to a single Eufy E15 Tuya device ID."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: EufyE15Coordinator, dev_id: str) -> None:
        super().__init__(coordinator)
        self._dev_id = dev_id

    @property
    def e15(self) -> E15State | None:
        """Return the current decoded state for this E15."""
        return (self.coordinator.data or {}).get(self._dev_id)

    @property
    def available(self) -> bool:
        """Return True when the coordinator has state for this E15."""
        state = self.e15
        return super().available and state is not None and state.available

    @property
    def device_info(self) -> DeviceInfo:
        """Return HA DeviceInfo for the E15."""
        state = self.e15
        return DeviceInfo(
            identifiers={(DOMAIN, self._dev_id)},
            manufacturer="eufy",
            model=f"Lawn Mower E15 ({MODEL_E15})",
            name=state.name if state else "Eufy Lawn Mower E15",
            sw_version=state.firmware_version if state else None,
            serial_number=self._dev_id,
        )
