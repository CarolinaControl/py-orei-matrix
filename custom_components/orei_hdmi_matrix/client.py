"""TCP client for OREI matrices. No Home Assistant dependencies."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
import logging
import re

from .protocol import MODEL_NAMES, PROTOCOLS, Protocol, guess_size

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 5
REPLY_TIMEOUT = 2
IDLE_TIMEOUT = 0.5  # a reply of unknown length is over after this much silence

_POWER_RE = re.compile(r"power\s+(on|off)", re.IGNORECASE)


class OreiError(Exception):
    """The matrix could not be reached, or did not do what was asked."""


class UnknownMatrixError(OreiError):
    """Something answered, but not with a command set we know."""


@dataclass(frozen=True)
class MatrixInfo:
    """What detection found out."""

    protocol: Protocol
    model: str
    inputs: int
    outputs: int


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

    def __init__(
        self,
        host: str,
        port: int,
        protocol: Protocol | None = None,
        outputs: int = 8,
    ) -> None:
        """Initialize the client."""
        self._host = host
        self._port = port
        self._protocol = protocol
        self._outputs = range(1, outputs + 1)
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._query_all = True

    async def detect(self) -> MatrixInfo:
        """Find the command set, model and size, and use them from now on."""
        async with self._lock:
            try:
                for protocol in PROTOCOLS.values():
                    for output in (0, 1):
                        text = await self._command(protocol.query.format(output=output))
                        if not (routes := protocol.parse(text)):
                            continue
                        model = _clean_model(await self._command(protocol.get_model))
                        inputs, outputs = guess_size(model) or (0, 0)
                        if output == 0:
                            outputs = max(routes)  # it listed them all
                        outputs = outputs or 8
                        # The routes in use can only raise the number of inputs
                        inputs = max(inputs or outputs, *routes.values())
                        self._protocol = protocol
                        self._outputs = range(1, outputs + 1)
                        return MatrixInfo(protocol, model, inputs, outputs)
                raise UnknownMatrixError("no reply to any known command")
            finally:
                await self._close()

    async def get_state(self) -> MatrixState:
        """Read power and every route over a single connection."""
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
                if wanted == list(self._outputs):
                    await self._send_route(input_id, "0", len(wanted))
                elif self._protocol.multi:
                    target = " ".join(map(str, wanted))
                    await self._send_route(input_id, target, len(wanted))
                else:
                    for output in wanted:
                        await self._send_route(input_id, str(output), 1)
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
                    self._protocol.power_on if on else self._protocol.power_off,
                    lambda text: _parse_power(text) is on,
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
            self._protocol.route.format(input=input_id, output=target),
            lambda text: len(self._protocol.parse(text)) >= count,
        )

    async def _read_power(self) -> bool | None:
        reply = await self._command(
            self._protocol.get_power, lambda text: _parse_power(text) is not None
        )
        return _parse_power(reply)

    async def _read_state(self) -> MatrixState:
        parse, query = self._protocol.parse, self._protocol.query
        power = await self._read_power()
        routes: dict[int, int] = {}
        if self._query_all:
            reply = await self._command(
                query.format(output=0),
                lambda text: len(parse(text)) >= len(self._outputs),
            )
            routes = parse(reply)
            if not routes:
                _LOGGER.debug("No reply to the all-outputs query, asking one by one")

        # Ask again for anything missing or garbled
        missing = [output for output in self._outputs if output not in routes]
        for output in missing:
            reply = await self._command(
                query.format(output=output),
                lambda text, output=output: output in parse(text),
            )
            if (source := parse(reply).get(output)) is None:
                if power is False:
                    # In standby it may not report routes
                    return MatrixState(power, routes)
                raise OreiError(f"no usable reply for output {output}: {reply!r}")
            routes[output] = source
        if len(missing) == len(self._outputs):
            # This firmware answers single queries only
            self._query_all = False
        return MatrixState(power, routes)

    async def _command(
        self, command: str, done: Callable[[str], bool] | None = None
    ) -> str:
        """Send a command and collect the reply.

        Stops when done() accepts the lines received so far. Without done(),
        stops when the matrix goes quiet.
        """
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
                    while not (done and done(_whole_lines(text))):
                        wait = IDLE_TIMEOUT if text and not done else None
                        async with asyncio.timeout(wait):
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


def _whole_lines(text: str) -> str:
    """Drop an unfinished last line, so that "input 16" is never read as 1."""
    return text[: max(text.rfind("\n"), text.rfind("\r")) + 1]


def _clean_model(text: str) -> str:
    """Pick the model name out of a reply that may hold an echo or a prompt."""
    for line in re.split(r"[\r\n]+", text):
        line = line.strip(" >\ufffd")
        if line and not line.endswith("!") and not re.match(r"E\d\d\b", line):
            return MODEL_NAMES.get(line, line)[:40]
    return ""


def _parse_power(text: str) -> bool | None:
    match = _POWER_RE.search(text)
    return None if match is None else match[1].lower() == "on"
