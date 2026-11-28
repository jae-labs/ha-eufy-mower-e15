"""Config flow for Eufy Robot Lawn Mower E15 (T2880)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.client import CleanTuyaClient, EufyCleanAuthError, EufyCleanError
from .const import CONF_DEVICE_ID, DOMAIN

_LOGGER = logging.getLogger(__name__)


class EufyE15ConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Eufy Lawn Mower E15."""

    VERSION = 1

    def __init__(self) -> None:
        self._reauth_entry: ConfigEntry | None = None
        self._email: str = ""

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start re-authentication when credentials fail."""
        self._reauth_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )
        self._email = str(entry_data.get(CONF_EMAIL, ""))
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm updated password for re-authentication."""
        errors: dict[str, str] = {}

        if user_input is not None and self._reauth_entry is not None:
            password = user_input[CONF_PASSWORD]
            client = CleanTuyaClient(
                session=async_get_clientsession(self.hass),
                email=self._email,
                password=password,
            )
            try:
                await client.login()
            except EufyCleanAuthError:
                errors["base"] = "invalid_auth"
            except EufyCleanError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during Eufy E15 reauth")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    self._reauth_entry,
                    data_updates={CONF_PASSWORD: password},
                )

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): str}),
            description_placeholders={"email": self._email},
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial credentials step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            email = user_input[CONF_EMAIL].strip()
            password = user_input[CONF_PASSWORD]
            manual_dev_id = (user_input.get(CONF_DEVICE_ID) or "").strip()

            client = CleanTuyaClient(
                session=async_get_clientsession(self.hass),
                email=email,
                password=password,
            )
            try:
                await client.login()
                if manual_dev_id:
                    await client.fetch_dps(manual_dev_id)
                    title = "Eufy Lawn Mower E15"
                else:
                    devices = await client.discover_e15_devices()
                    if not devices:
                        return self.async_abort(reason="no_e15_found")
                    title = (
                        devices[0].name
                        if len(devices) == 1
                        else f"Eufy Lawn Mower E15 ({email})"
                    )
            except EufyCleanAuthError:
                errors["base"] = "invalid_auth"
            except EufyCleanError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during Eufy E15 setup")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(email.lower())
                self._abort_if_unique_id_configured()
                data: dict[str, Any] = {
                    CONF_EMAIL: email,
                    CONF_PASSWORD: password,
                }
                if manual_dev_id:
                    data[CONF_DEVICE_ID] = manual_dev_id
                return self.async_create_entry(title=title, data=data)

        schema = vol.Schema(
            {
                vol.Required(CONF_EMAIL): str,
                vol.Required(CONF_PASSWORD): str,
                vol.Optional(CONF_DEVICE_ID, default=""): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
