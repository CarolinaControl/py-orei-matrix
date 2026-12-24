"""Tests against the fake matrix."""

import asyncio
import time

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
import voluptuous as vol

from custom_components.orei_hds808.client import OreiClient, OreiError
from custom_components.orei_hds808.const import DOMAIN
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

NAMES = {f"input_{i}": f"Source {i}" for i in range(1, 9)} | {
    f"output_{i}": f"TV {i}" for i in range(1, 9)
}
TV1 = "select.orei_hds808_output_1"
POWER = "switch.orei_hds808_power"


@pytest.fixture
async def entry(hass, matrix):
    entry = MockConfigEntry(
        domain=DOMAIN, data={"host": "127.0.0.1", "port": matrix.port}, options=NAMES
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_poll_uses_one_connection(matrix):
    matrix.routes[3] = 5
    state = await OreiClient("127.0.0.1", matrix.port).get_state()
    assert state.power is True and state.routes[3] == 5 and len(state.routes) == 8
    assert matrix.connections == 1
    assert matrix.commands == ["get power", "get output 0 source"]


@pytest.mark.parametrize(
    "quirk", ["bulk", "multi", "garble_once", "newline", "close_after_reply"]
)
async def test_firmware_quirks(matrix, quirk):
    setattr(matrix, quirk, not getattr(matrix, quirk))
    client = OreiClient("127.0.0.1", matrix.port)
    assert len((await client.get_state()).routes) == 8
    state = await client.set_route(4, [2, 8])
    assert state.routes[2] == state.routes[8] == 4 and state.routes[1] == 1
    state = await client.set_route(6, range(1, 9))
    assert set(state.routes.values()) == {6}


async def test_offline_fails_fast(matrix):
    await matrix.stop()
    start = time.monotonic()
    with pytest.raises(OreiError):
        await OreiClient("127.0.0.1", matrix.port).get_state()
    assert time.monotonic() - start < 1


async def test_polls_and_taps_never_overlap(matrix):
    client = OreiClient("127.0.0.1", matrix.port)
    await asyncio.gather(
        client.get_state(), client.set_route(2, [1]), client.set_route(3, [2])
    )
    assert (matrix.routes[1], matrix.routes[2]) == (2, 3)
    assert matrix.connections == 3


async def test_entities(hass, matrix, entry):
    state = hass.states.get(TV1)
    assert state.state == "Source 1"
    assert state.attributes["options"][1] == "Source 2"
    assert state.attributes["output_name"] == "TV 1"
    assert state.attributes["input_id"] == 1
    assert state.name == "HDMI Matrix TV 1"
    assert hass.states.get(POWER).state == "on"

    await hass.services.async_call(
        "select", "select_option", {"entity_id": TV1, "option": "Source 7"}, blocking=True
    )
    assert matrix.routes[1] == 7
    assert hass.states.get(TV1).state == "Source 7"


async def test_front_panel_change(hass, matrix, entry):
    matrix.routes[1] = 3
    await entry.runtime_data.async_refresh()
    assert hass.states.get(TV1).state == "Source 3"


async def test_failed_switch_is_not_shown(hass, matrix, entry):
    matrix.ignore_sets = True
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            "select", "select_option", {"entity_id": TV1, "option": "Source 7"}, blocking=True
        )
    assert hass.states.get(TV1).state == "Source 1"


async def test_offline_then_back(hass, matrix, entry):
    port = matrix.port
    entry.runtime_data.client._port = 1
    await entry.runtime_data.async_refresh()
    assert hass.states.get(TV1).state == "unavailable"
    entry.runtime_data.client._port = port
    await entry.runtime_data.async_refresh()
    assert hass.states.get(TV1).state == "Source 1"


async def test_power_and_standby(hass, matrix, entry):
    matrix.standby_silent = True
    await hass.services.async_call("switch", "turn_off", {"entity_id": POWER}, blocking=True)
    assert matrix.power is False
    await entry.runtime_data.async_refresh()
    assert hass.states.get(POWER).state == "off"
    assert hass.states.get(TV1).state == "Source 1"
    await hass.services.async_call("switch", "turn_on", {"entity_id": POWER}, blocking=True)
    assert hass.states.get(POWER).state == "on"


async def test_set_route_action(hass, matrix, entry):
    async def call(**data):
        await hass.services.async_call(DOMAIN, "set_route", data, blocking=True)

    await call(input_id=2, output_id=[2, 8])
    assert matrix.routes == {1: 1, 2: 2, 3: 1, 4: 1, 5: 1, 6: 1, 7: 1, 8: 2}
    await call(input_id=5, output_id=0)
    assert set(matrix.routes.values()) == {5}
    with pytest.raises(vol.Invalid):
        await call(input_id=9, output_id=1)
    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await call(input_id=1, output_id=1)


async def test_setup_flow(hass, matrix):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"host": "127.0.0.1", "port": 1})
    assert result["errors"] == {"base": "cannot_connect"}
    result = await flow.async_configure(
        result["flow_id"], {"host": " 127.0.0.1", "port": matrix.port}
    )
    assert result["step_id"] == "names"
    result = await flow.async_configure(result["flow_id"], NAMES | {"input_2": "source 1"})
    assert result["errors"] == {"input_2": "duplicate_name"}
    result = await flow.async_configure(result["flow_id"], NAMES)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert hass.states.get(TV1).state == "Source 1"

    # Adding it twice
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "port": matrix.port}
    )
    assert result["reason"] == "already_configured"


async def test_rename_and_reconfigure(hass, matrix, entry):
    options = hass.config_entries.options
    result = await options.async_init(entry.entry_id)
    await options.async_configure(result["flow_id"], NAMES | {"input_1": "Cable"})
    await hass.async_block_till_done()
    assert hass.states.get(TV1).state == "Cable"

    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "localhost", "port": matrix.port}
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["host"] == "localhost"
