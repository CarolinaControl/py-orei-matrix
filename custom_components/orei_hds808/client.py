"""TCP client for the OREI HDS-808. Has no Home Assistant dependencies."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
import logging
import re

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 5
REPLY_TIMEOUT = 2
OUTPUTS = range(1, 9)

# "HDMI out 1 video source HDMI 5"
_ROUTE_RE = re.compile(r"HDMI out ([1-8]) video source HDMI ([1-8])", re.IGNORECASE)
_POWER_RE = re.compile(r"power\s+(on|off)", re.IGNORECASE)


class OreiError(Exception):
    """The matrix could not be reached, or did not do what was asked."""


@dataclass(frozen=True)
class MatrixState:
    """What the matrix last reported."""

    power: bool | None = None
    routes: dict[int, int] = field(default_factory=dict)  # output -> input


class OreiClient:
    """Talks to the matrix, one short connection at a time.

    The matrix can garble replies when two connections overlap, so a lock
    keeps polls and button presses from running at the same time.
    """

    def __init__(self, host: str, port: int) -> None:
        """Initialize the client."""
        self._host = host
        self._port = port
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._query_all = True

    async def get_state(self) -> MatrixState:
        """Read power and all 8 routes over a single connection."""
        async with self._lock:
            try:
                return await self._read_state()
            finally:
                await self._close()

    async def set_route(self, input_id: int, outputs: Iterable[int]) -> MatrixState:
        """Send an input to outputs, then check that the matrix switched."""
        wanted = sorted(set(outputs))
        async with self._lock:
            try:
                target = "0" if wanted == list(OUTPUTS) else " ".join(map(str, wanted))
                await self._send_route(input_id, target, len(wanted))
                state = await self._read_state()

                # Retry anything that didn't switch, one output at a time
                missed = [o for o in wanted if state.routes.get(o) != input_id]
                if missed:
                    for output in missed:
                        await self._send_route(input_id, str(output), 1)
                    state = await self._read_state()
                    missed = [o for o in wanted if state.routes.get(o) != input_id]
                if missed:
                    raise OreiError(
                        f"the matrix did not switch output(s) {missed} to input {input_id}"
                    )
                return state
            finally:
                await self._close()

    async def set_power(self, on: bool) -> None:
        """Turn the matrix on or off."""
        word = "on" if on else "off"
        async with self._lock:
            try:
                reply = await self._command(
                    f"power {word}", lambda text: _parse_power(text) is on
                )
                if _parse_power(reply) is on:
                    return
                # No clear confirmation, so ask
                if await self._read_power() is not on:
                    raise OreiError(f"the matrix did not confirm power {word}")
            finally:
                await self._close()

    async def _send_route(self, input_id: int, target: str, count: int) -> None:
        await self._command(
            f"set input {input_id} to {target}",
            lambda text: len(_ROUTE_RE.findall(text)) >= count,
        )

    async def _read_power(self) -> bool | None:
        reply = await self._command(
            "get power", lambda text: _parse_power(text) is not None
        )
        return _parse_power(reply)

    async def _read_state(self) -> MatrixState:
        power = await self._read_power()
        routes: dict[int, int] = {}
        if self._query_all:
            reply = await self._command(
                "get output 0 source", lambda text: len(_parse_routes(text)) == 8
            )
            routes = _parse_routes(reply)
            if not routes:
                _LOGGER.debug("No reply to the all-outputs query, asking one by one")

        # Ask again for anything missing or garbled
        missing = [output for output in OUTPUTS if output not in routes]
        for output in missing:
            reply = await self._command(
                f"get output {output} source",
                lambda text, output=output: output in _parse_routes(text),
            )
            if (source := _parse_routes(reply).get(output)) is None:
                if power is False:
                    # In standby it may not report routes
                    return MatrixState(power, routes)
                raise OreiError(f"no usable reply for output {output}: {reply!r}")
            routes[output] = source
        if len(missing) == len(OUTPUTS):
            # This firmware answers single queries only
            self._query_all = False
        return MatrixState(power, routes)

    async def _command(self, command: str, done) -> str:
        """Send a command and collect the reply until done(text) or a timeout."""
        for attempt in (1, 2):
            fresh = self._writer is None
            await self._connect()
            assert self._reader and self._writer
            text = ""
            closed = False
            try:
                self._writer.write(f"{command}\r\n".encode("ascii"))
                await self._writer.drain()
                async with asyncio.timeout(REPLY_TIMEOUT):
                    while not done(text):
                        data = await self._reader.read(1024)
                        if not data:
                            closed = True
                            break
                        # The matrix sometimes sends stray non-ASCII bytes
                        text += data.decode("ascii", errors="replace")
            except TimeoutError:
                pass
            except OSError as err:
                closed = True
                if attempt == 2:
                    raise OreiError(f"connection lost: {err}") from err
            _LOGGER.debug("%s -> %r", command, text)
            if closed:
                await self._close()
                # A reused connection the matrix had closed: try once more
                if not text and (attempt == 1 or not fresh):
                    continue
            return text
        return ""

    async def _connect(self) -> None:
        if self._writer is not None:
            return
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                self._reader, self._writer = await asyncio.open_connection(
                    self._host, self._port
                )
        except (OSError, TimeoutError) as err:
            raise OreiError(
                f"cannot connect to {self._host}:{self._port}: {err or 'timed out'}"
            ) from err

    async def _close(self) -> None:
        writer, self._reader, self._writer = self._writer, None, None
        if writer is None:
            return
        writer.close()
        try:
            async with asyncio.timeout(1):
                await writer.wait_closed()
        except (OSError, TimeoutError):
            pass


def _parse_routes(text: str) -> dict[int, int]:
    return {int(out): int(source) for out, source in _ROUTE_RE.findall(text)}


def _parse_power(text: str) -> bool | None:
    match = _POWER_RE.search(text)
    return None if match is None else match[1].lower() == "on"
