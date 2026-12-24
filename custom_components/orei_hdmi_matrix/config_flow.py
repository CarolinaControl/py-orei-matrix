"""Setup screens."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_MODEL, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import config_validation as cv

from .client import MatrixInfo, OreiClient, OreiError, UnknownMatrixError
from .const import (
    CONF_INPUTS,
    CONF_OUTPUTS,
    CONF_PROTOCOL,
    DEFAULT_PORT,
    DOMAIN,
    INPUT_KEY,
    MAX_PORTS,
    OUTPUT_KEY,
)
from .coordinator import OreiConfigEntry


def _connection_schema(defaults: Mapping[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_HOST, default=defaults.get(CONF_HOST, vol.UNDEFINED)
            ): cv.string,
            vol.Required(
                CONF_PORT, default=defaults.get(CONF_PORT, DEFAULT_PORT)
            ): cv.port,
        }
    )


def _names_schema(data: Mapping[str, Any], names: Mapping[str, Any]) -> vol.Schema:
    fields = {}
    for key, label, count in (
        (INPUT_KEY, "Input {}", data[CONF_INPUTS]),
        (OUTPUT_KEY, "Output {}", data[CONF_OUTPUTS]),
    ):
        for port in range(1, count + 1):
            name = key.format(port)
            default = names.get(name, label.format(port))
            fields[vol.Required(name, default=default)] = cv.string
    return vol.Schema(fields)


def _clean_names(user_input: dict[str, str]) -> tuple[dict[str, str], dict[str, str]]:
    """Trim the names and check them. Returns (names, errors)."""
    names = {key: value.strip() for key, value in user_input.items()}
    errors = {key: "empty_name" for key, value in names.items() if not value}
    seen: set[str] = set()
    for key, value in names.items():
        # Source names are the picker's options, so each must be different
        if not value or not key.startswith(INPUT_KEY.format("")):
            continue
        if value.casefold() in seen:
            errors[key] = "duplicate_name"
        seen.add(value.casefold())
    return names, errors


async def _detect(user_input: dict[str, Any]) -> tuple[MatrixInfo | None, dict]:
    """Return (what was found, errors)."""
    client = OreiClient(user_input[CONF_HOST], user_input[CONF_PORT])
    try:
        return await client.detect(), {}
    except UnknownMatrixError:
        return None, {"base": "unknown_matrix"}
    except OreiError:
        return None, {"base": "cannot_connect"}


class OreiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add or reconfigure a matrix."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._data: dict[str, Any] = {}

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: OreiConfigEntry) -> OreiOptionsFlow:
        """Return the flow behind the Configure button."""
        return OreiOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address."""
        errors = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            info, errors = await _detect(user_input)
            if info:
                self._data = user_input | {
                    CONF_PROTOCOL: info.protocol.key,
                    CONF_MODEL: info.model,
                    CONF_INPUTS: info.inputs,
                    CONF_OUTPUTS: info.outputs,
                }
                return await self.async_step_size()
        return self.async_show_form(
            step_id="user",
            data_schema=_connection_schema(user_input or {}),
            errors=errors,
        )

    async def async_step_size(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show what was found, and let the number of ports be corrected."""
        if user_input is not None:
            self._data |= user_input
            return await self.async_step_names()
        ports = vol.All(vol.Coerce(int), vol.Range(1, MAX_PORTS))
        return self.async_show_form(
            step_id="size",
            data_schema=vol.Schema(
                {
                    vol.Required(key, default=self._data[key]): ports
                    for key in (CONF_INPUTS, CONF_OUTPUTS)
                }
            ),
            description_placeholders={"model": self._data[CONF_MODEL] or "OREI matrix"},
        )

    async def async_step_names(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the source and TV names."""
        errors = {}
        if user_input is not None:
            names, errors = _clean_names(user_input)
            if not errors:
                return self.async_create_entry(
                    title=f"OREI {self._data[CONF_MODEL] or 'HDMI matrix'}",
                    data=self._data,
                    options=names,
                )
        return self.async_show_form(
            step_id="names",
            data_schema=_names_schema(self._data, user_input or {}),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            if user_input[CONF_HOST] != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            info, errors = await _detect(user_input)
            if info:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=user_input | {CONF_PROTOCOL: info.protocol.key},
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=_connection_schema(user_input or entry.data),
            errors=errors,
        )


class OreiOptionsFlow(OptionsFlowWithReload):
    """Rename sources and TVs."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the names."""
        errors = {}
        if user_input is not None:
            names, errors = _clean_names(user_input)
            if not errors:
                return self.async_create_entry(data=names)
        return self.async_show_form(
            step_id="init",
            data_schema=_names_schema(
                self.config_entry.data, user_input or self.config_entry.options
            ),
            errors=errors,
        )
