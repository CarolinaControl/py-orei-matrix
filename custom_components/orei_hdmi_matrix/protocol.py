"""The command sets that OREI matrices use. No Home Assistant dependencies."""

from __future__ import annotations

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Protocol:
    """One command set. Output 0 means every output."""

    key: str
    route: str  # switch {output} to {input}
    query: str  # ask what {output} is showing
    reply: re.Pattern[str]  # one route in a reply, with groups "out" and "in"
    power_on: str
    power_off: str
    get_power: str
    get_model: str
    multi: bool = False  # {output} may be a list such as "1 3"

    def parse(self, text: str) -> dict[int, int]:
        """Return the routes in a reply, as output -> input."""
        return {int(m["out"]): int(m["in"]) for m in self.reply.finditer(text)}


# HDS-808 and HDS-816. "HDMI out 1 video source HDMI 5"
HDS = Protocol(
    key="hds",
    route="set input {input} to {output}",
    query="get output {output} source",
    reply=re.compile(r"HDMI out (?P<out>\d+) video source HDMI (?P<in>\d+)", re.I),
    power_on="power on",
    power_off="power off",
    get_power="get power",
    get_model="get model",
    multi=True,
)

# UHD models such as the UHD-808 and UHD-1616. "input 5 -> output 1"
UHD = Protocol(
    key="uhd",
    route="s in {input} av out {output}!",
    query="r av out {output}!",
    reply=re.compile(r"input\s*(?P<in>\d+)\s*->\s*output\s*(?P<out>\d+)", re.I),
    power_on="s power 1!",
    power_off="s power 0!",
    get_power="r power!",
    get_model="r type!",
)

# BK models such as the BK-404 and BK-808. "output1->input5"
BK = Protocol(
    key="bk",
    route="s output {output} in source {input}!",
    query="r output {output} in source!",
    reply=re.compile(r"output\s*(?P<out>\d+)\s*->\s*input\s*(?P<in>\d+)", re.I),
    power_on="power 1!",
    power_off="power 0!",
    get_power="r power!",
    get_model="r type!",
)

# Detection order. HDS goes last: its commands have no "!", so another model
# would treat one as the start of the next command and misread that too.
PROTOCOLS = {protocol.key: protocol for protocol in (UHD, BK, HDS)}

# What some models call themselves, from their manuals
MODEL_NAMES = {"HDP-MX988H": "HDS-808", "HDP-MXB88DA": "UHD-808"}

_SIZE_PATTERNS = (
    re.compile(r"\b(\d{1,2})\s*x\s*(\d{1,2})\b", re.I),  # 8x8 HDMI2.1 Matrix
    re.compile(r"-(\d{1,2})(\d{2})(?!\d)"),  # HDS-816, UHD-1616
    re.compile(r"\bUHD(\d)(\d)-"),  # UHD48-EX230-K
)


def guess_size(model: str) -> tuple[int, int] | None:
    """Work out (inputs, outputs) from a model name."""
    for pattern in _SIZE_PATTERNS:
        if (match := pattern.search(model)) and int(match[1]) and int(match[2]):
            return int(match[1]), int(match[2])
    return None
