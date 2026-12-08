"""Script parsing.

Syntax:
    @Character = voice          cast a character to a voice
    [Character/expression] text
    [Character] text            switch speaker, keep default expression
    [expression] text           same speaker, new expression
    text                        inherits previous speaker and expression
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from .textutil import slugify

_CAST = re.compile(r"^@\s*([^=]+?)\s*=\s*(\S+)\s*$")
_TAG = re.compile(r"^\[([^\]]+)\]\s*(.*)$")


@dataclass(frozen=True)
class Line:
    character: str
    voice: str
    expression: str | None
    text: str


def parse_script(script: str, default_voice: str, known_voices: Iterable[str]) -> list[Line]:
    known = set(known_voices)
    cast: dict[str, str] = {}
    lines: list[Line] = []
    character, voice, expression = default_voice, default_voice, None

    for raw in script.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = _CAST.match(line)
        if m:
            cast[slugify(m.group(1))] = slugify(m.group(2))
            continue
        m = _TAG.match(line)
        if m:
            tag, line = m.group(1), m.group(2).strip()
            if "/" in tag:
                who, expr = tag.split("/", 1)
                character, expression = who.strip(), slugify(expr)
                voice = cast.get(slugify(who), slugify(who))
            elif slugify(tag) in cast or slugify(tag) in known:
                character, expression = tag.strip(), None
                voice = cast.get(slugify(tag), slugify(tag))
            else:
                expression = slugify(tag)
            if not line:
                continue
        lines.append(Line(character, voice, expression, line))
    return lines
