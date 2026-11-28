"""DataUpdateCoordinator for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api.client import (
    CleanTuyaClient,
    E15DeviceInfo,
    E15State,
    EufyCleanAuthError,
    EufyCleanError,
)
from .const import DOMAIN

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry

_LOGGER = logging.getLogger(__name__)
_POLL_INTERVAL = timedelta(seconds=60)


class EufyE15Coordinator(DataUpdateCoordinator[dict[str, E15State]]):
    """Poll Tuya Cloud DPs for Eufy Lawn Mower E15 (T2880)."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: CleanTuyaClient,
        *,
        configured_dev_id: str | None = None,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=_POLL_INTERVAL,
        )
        self.config_entry = entry
        self.client = client
        self._configured_dev_id = configured_dev_id
        self._devices: list[E15DeviceInfo] = []

    async def _async_update_data(self) -> dict[str, E15State]:
        """Discover E15 devices (if needed) and fetch live Tuya DPs."""
        try:
            if not self._devices:
                if self._configured_dev_id:
                    self._devices = [
                        E15DeviceInfo(
                            dev_id=self._configured_dev_id,
                            name="Eufy Lawn Mower E15",
                        )
                    ]
                else:
                    self._devices = await self.client.discover_e15_devices()
                    if not self._devices:
                        raise UpdateFailed("No Eufy Lawn Mower E15 (T2880) found")

            existing = self.data or {}
            states: dict[str, E15State] = {}
            for dev in self._devices:
                state = existing.get(dev.dev_id) or E15State(
                    dev_id=dev.dev_id,
                    name=dev.name,
                    firmware_version=dev.firmware_version,
                )
                state.name = dev.name
                state.available = True
                dps = await self.client.fetch_dps(dev.dev_id)
                if dps:
                    state.apply_dps(dps)
                states[dev.dev_id] = state
            return states
        except EufyCleanAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except EufyCleanError as err:
            raise UpdateFailed(str(err)) from err

    async def async_send_command(self, dev_id: str, action: str) -> None:
        """Send a mower DP command and refresh state."""
        try:
            await self.client.send_command(dev_id, action)
        except EufyCleanError as err:
            raise HomeAssistantError(str(err)) from err
        await self.async_request_refresh()
