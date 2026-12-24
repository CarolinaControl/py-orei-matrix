"""A fake matrix on a local port."""

import asyncio
import re

import pytest

from custom_components.orei_hdmi_matrix import client as client_module


@pytest.fixture(autouse=True)
def _setup(enable_custom_integrations, socket_enabled, monkeypatch):
    monkeypatch.setattr(client_module, "REPLY_TIMEOUT", 0.15)
    monkeypatch.setattr(client_module, "IDLE_TIMEOUT", 0.05)
    monkeypatch.setattr(client_module, "CONNECT_TIMEOUT", 0.5)


class FakeMatrix:
    """Answers like the matrix; the flags make it misbehave."""

    def __init__(self):
        self.routes = {o: 1 for o in range(1, 9)}
        self.power = True
        self.commands = []
        self.connections = 0
        self.bulk = True  # supports "get output 0 source"
        self.multi = True  # supports "set input 1 to 2 3"
        self.ignore_sets = False
        self.garble_once = False
        self.newline = True
        self.close_after_reply = False
        self.standby_silent = False

    async def start(self):
        self.server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.port = self.server.sockets[0].getsockname()[1]

    async def stop(self):
        self.server.close()

    async def handle(self, reader, writer):
        self.connections += 1
        while line := await reader.readline():
            command = line.decode().strip()
            self.commands.append(command)
            if reply := self.reply(command):
                writer.write(reply)
                await writer.drain()
            if self.close_after_reply:
                break
        writer.close()

    def reply(self, command):
        words = command.split()
        if command.endswith("!"):
            return b""
        lines = []
        if command == "get model":
            lines = ["HDP-MX988H"]
        elif command == "get power":
            lines = [f"Power {'on' if self.power else 'off'}"]
        elif words[0] == "power":
            self.power = words[1] == "on"
            lines = [f"Power {words[1]}"]
            if self.power:
                lines += ["System Initializing...", "Initialization Finished!"]
        elif command.startswith("get output"):
            if self.standby_silent and not self.power:
                return b""
            out = int(words[2])
            if out == 0 and not self.bulk:
                return b""
            for o in range(1, 9) if out == 0 else [out]:
                lines.append(f"HDMI out {o} video source HDMI {self.routes[o]}")
        elif command.startswith("set input"):
            outs = [int(w) for w in words[4:]]
            if self.ignore_sets or (len(outs) > 1 and not self.multi):
                return b""
            for o in range(1, 9) if outs == [0] else outs:
                self.routes[o] = int(words[2])
                lines.append(f"Set HDMI out {o} video source HDMI {words[2]}")
        data = "\r\n".join(lines).encode() + (b"\r\n" if self.newline else b"")
        if self.garble_once and command == "get output 0 source":
            self.garble_once = False
            data = data.replace(b"out 8 video", b"out 8 \xa5ideo")
        return data


class BangMatrix(FakeMatrix):
    """A model whose commands end in "!". Text without one stays buffered."""

    def __init__(self, inputs, outputs, bk=False, model="8x8 HDMI2.1 Matrix"):
        super().__init__()
        self.inputs, self.outputs, self.bk, self.model = inputs, outputs, bk, model
        self.routes = {o: 1 for o in range(1, outputs + 1)}

    async def handle(self, reader, writer):
        self.connections += 1
        buffer = ""
        while data := await reader.read(1024):
            buffer += data.decode()
            while "!" in buffer:
                command, _, buffer = buffer.partition("!")
                command = command.strip("\r\n")
                self.commands.append(command)
                writer.write(self.reply(command))
                await writer.drain()
        writer.close()

    def reply(self, command):
        if self.bk:
            route, query = (
                r"s output (\d+) in source (\d+)",
                r"r output (\d+) in source",
            )
            power, line = r"power ([01])", "output{o}->input{i}"
        else:
            route, query = r"s in (\d+) av out (\d+)", r"r av out (\d+)"
            power, line = r"s power ([01])", "input {i} -> output {o}"
        if command == "r type":
            lines = [self.model]
        elif command == "r power":
            lines = [f"power {'on' if self.power else 'off'}"]
        elif match := re.fullmatch(power, command):
            self.power = match[1] == "1"
            lines = [f"power {'on' if self.power else 'off'}"]
        elif match := re.fullmatch(route, command) or re.fullmatch(query, command):
            numbers = [int(n) for n in match.groups()]
            out = numbers[0] if self.bk else numbers[-1]
            outs = list(self.routes) if out == 0 else [out]
            if len(numbers) == 2:
                for o in outs:
                    self.routes[o] = numbers[1] if self.bk else numbers[0]
            lines = [line.format(o=o, i=self.routes[o]) for o in outs]
        else:
            lines = ["E00"]
        return ("\r\n".join(lines) + "\r\n").encode()


@pytest.fixture
async def matrix(socket_enabled):
    fake = FakeMatrix()
    await fake.start()
    yield fake
    await fake.stop()
