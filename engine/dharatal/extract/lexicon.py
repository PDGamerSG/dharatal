"""Loads the editable vocabulary (column roles, structure names, parameters)."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

PACKS = Path(__file__).resolve().parent.parent / "packs"


def load_pack(name: str) -> dict[str, Any]:
    with open(PACKS / name, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


class Lexicon:
    def __init__(self) -> None:
        syn = load_pack("synonyms.yaml")
        self.roles = [
            (r["role"], [re.compile(p, re.I) for p in r["any"]]) for r in syn["roles"]
        ]
        self.traffic_roles = [
            (r["role"], [re.compile(p, re.I) for p in r["any"]]) for r in syn.get("traffic_roles", [])
        ]
        self.types = [
            (t["type"], [re.compile(p, re.I) for p in t["any"]]) for t in syn["structure_types"]
        ]
        self.families: dict[str, str] = {}
        for family, members in syn["families"].items():
            for m in members:
                self.families[m] = family
        self.labels: dict[str, str] = syn["labels"]

    def role_of(self, header: str, traffic: bool = False) -> str | None:
        """Role of a column heading. ``traffic`` reads it as a column of a classified traffic count."""
        text = re.sub(r"\s+", " ", header or "").strip()
        if not text:
            return None
        for role, patterns in self.traffic_roles if traffic else self.roles:
            if any(p.search(text) for p in patterns):
                return role
        return None

    def structure_type(self, text: str | None) -> str | None:
        if not text:
            return None
        for kind, patterns in self.types:
            if any(p.search(text) for p in patterns):
                return kind
        return None

    def family(self, kind: str | None) -> str | None:
        return self.families.get(kind or "")

    def label(self, kind: str | None) -> str:
        return self.labels.get(kind or "", (kind or "structure").replace("_", " "))


@lru_cache(maxsize=1)
def lexicon() -> Lexicon:
    return Lexicon()
