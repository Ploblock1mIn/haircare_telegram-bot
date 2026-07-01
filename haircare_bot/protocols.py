from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Protocol:
    key: str
    title: str
    short_text: str


PROTOCOLS: dict[str, Protocol] = {
    "smoothness": Protocol(
        key="smoothness",
        title="Гладкость",
        short_text="Вымой голову мягким шампунем. Перед сушкой нанеси термозащиту.",
    ),
    "recovery": Protocol(
        key="recovery",
        title="Восстановление",
        short_text="Нанеси питательную маску по длине. Высуши волосы тёплым воздухом.",
    ),
    "glass": Protocol(
        key="glass",
        title="Салонное стекло",
        short_text="При укладке направляй воздух от корней к кончикам. В конце добавь немного средства для блеска.",
    ),
}

PROTOCOL_CYCLE: tuple[str, ...] = ("smoothness", "recovery", "smoothness", "glass")


def get_protocol(protocol_key: str) -> Protocol:
    return PROTOCOLS[protocol_key]


def get_cycle_protocol(index: int) -> Protocol:
    return get_protocol(PROTOCOL_CYCLE[index % len(PROTOCOL_CYCLE)])


def next_cycle_index(index: int) -> int:
    return (index + 1) % len(PROTOCOL_CYCLE)
