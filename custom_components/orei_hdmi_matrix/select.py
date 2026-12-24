"""One source picker per matrix output."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import INPUT_KEY, OUTPUT_KEY
from .coordinator import OreiConfigEntry, OreiCoordinator
from .entity import OreiEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OreiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the source pickers."""
    coordinator = entry.runtime_data
    async_add_entities(
        OreiOutputSelect(coordinator, output) for output in coordinator.outputs
    )


class OreiOutputSelect(OreiEntity, SelectEntity):
    """Which input an output is showing."""

    def __init__(self, coordinator: OreiCoordinator, output: int) -> None:
        """Initialize the picker."""
        super().__init__(coordinator, f"output_{output}")
        names = coordinator.config_entry.options
        self._output = output
        self._attr_translation_key = "output"
        self._attr_name = names.get(OUTPUT_KEY.format(output), f"Output {output}")
        self._attr_options = [
            names.get(INPUT_KEY.format(port), f"Input {port}")
            for port in coordinator.inputs
        ]
        # The same for everyone, whatever the TVs are called, so that the
        # example dashboard works without editing entity IDs
        self.entity_id = f"select.orei_hdmi_matrix_output_{output}"

    @property
    def current_option(self) -> str | None:
        """Return the name of the current input."""
        source = self.coordinator.data.routes.get(self._output)
        if source is None or source > len(self.options):
            return None
        return self.options[source - 1]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the port numbers and the TV's name, for dashboards."""
        return {
            "input_id": self.coordinator.data.routes.get(self._output),
            "output_id": self._output,
            "output_name": self._attr_name,
        }

    async def async_select_option(self, option: str) -> None:
        """Switch to another input."""
        await self.coordinator.async_set_route(
            self.options.index(option) + 1, [self._output]
        )
