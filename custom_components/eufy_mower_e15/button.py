"""Button platform for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription

from .entity import EufyE15Entity

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.entity_platform import AddEntitiesCallback

    from . import EufyE15ConfigEntry
    from .coordinator import EufyE15Coordinator


@dataclass(frozen=True, kw_only=True)
class E15ButtonDescription(ButtonEntityDescription):
    """Describes an action button on the Eufy Lawn Mower E15."""

    action: str


BUTTONS: tuple[E15ButtonDescription, ...] = (
    E15ButtonDescription(
        key="start_mowing",
        name="Start mowing",
        icon="mdi:play",
        action="start",
    ),
    E15ButtonDescription(
        key="pause_mowing",
        name="Pause mowing",
        icon="mdi:pause",
        action="pause",
    ),
    E15ButtonDescription(
        key="resume_mowing",
        name="Resume mowing",
        icon="mdi:play-pause",
        action="resume",
    ),
    E15ButtonDescription(
        key="return_to_dock",
        name="Return to dock",
        icon="mdi:home-map-marker",
        action="dock",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,  # noqa: ARG001
    entry: EufyE15ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Eufy Lawn Mower E15 control buttons."""
    coordinator = entry.runtime_data
    async_add_entities(
        EufyE15Button(coordinator, dev_id, desc)
        for dev_id in (coordinator.data or {})
        for desc in BUTTONS
    )


class EufyE15Button(EufyE15Entity, ButtonEntity):
    """Mower command button."""

    entity_description: E15ButtonDescription

    def __init__(
        self,
        coordinator: EufyE15Coordinator,
        dev_id: str,
        description: E15ButtonDescription,
    ) -> None:
        super().__init__(coordinator, dev_id)
        self.entity_description = description
        self._attr_unique_id = f"{dev_id}_{description.key}"

    async def async_press(self) -> None:
        """Dispatch the command over Tuya Cloud."""
        await self.coordinator.async_send_command(
            self._dev_id, self.entity_description.action
        )
