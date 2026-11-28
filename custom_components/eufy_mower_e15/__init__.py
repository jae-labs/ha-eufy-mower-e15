"""Home Assistant integration for the Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.client import CleanTuyaClient, EufyCleanAuthError, EufyCleanError
from .const import CONF_DEVICE_ID, PLATFORMS
from .coordinator import EufyE15Coordinator

type EufyE15ConfigEntry = ConfigEntry[EufyE15Coordinator]


async def async_setup_entry(
    hass: HomeAssistant, entry: EufyE15ConfigEntry
) -> bool:
    """Set up Eufy Lawn Mower E15 from a config entry."""
    client = CleanTuyaClient(
        session=async_get_clientsession(hass),
        email=entry.data[CONF_EMAIL],
        password=entry.data[CONF_PASSWORD],
    )
    try:
        await client.login()
    except EufyCleanAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except EufyCleanError as err:
        raise ConfigEntryNotReady(str(err)) from err

    coordinator = EufyE15Coordinator(
        hass,
        entry,
        client,
        configured_dev_id=entry.data.get(CONF_DEVICE_ID) or None,
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: EufyE15ConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
