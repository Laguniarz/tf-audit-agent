"""Fałszywy klient API: odtwarza zapisany scenariusz odpowiedzi i zapamiętuje zapytania.

Dzięki niemu pętla agenta jest testowana bez klucza API, za darmo i powtarzalnie.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace as NS


def text(t: str):
    return NS(type="text", text=t)


def tool(id_: str, name: str, **inp):
    return NS(type="tool_use", id=id_, name=name, input=inp)


def resp(*blocks, stop: str | None = None):
    stop = stop or ("tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn")
    return NS(stop_reason=stop, content=list(blocks), model="claude-opus-5-5",
              usage=NS(input_tokens=1000, output_tokens=200, cache_read_input_tokens=0,
                       cache_creation_input_tokens=0))


class FakeClient:
    def __init__(self, script: list):
        self.script = list(script)
        self.calls: list[dict] = []
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        if not self.script:
            raise AssertionError("scenariusz się skończył, a agent dalej woła API")
        return self.script.pop(0)
