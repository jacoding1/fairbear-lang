"""Static types for Fairbear."""

from __future__ import annotations

from typing import Dict, List, Optional


class Type:
    name = "?"

    def show(self) -> str:
        return self.name

    def __repr__(self) -> str:
        return self.show()

    @property
    def is_numeric(self) -> bool:
        return self is NUMBER or self is DECIMAL

    @property
    def is_object(self) -> bool:
        """Values that live on the heap in the C backend (need reference counting)."""
        return not (self in (NUMBER, DECIMAL, BOOLEAN, NOTHING))


class Prim(Type):
    def __init__(self, name: str):
        self.name = name


NUMBER = Prim("Number")
DECIMAL = Prim("Decimal")
TEXT = Prim("Text")
BOOLEAN = Prim("Boolean")
NOTHING = Prim("Nothing")
PRIMS = {t.name: t for t in (NUMBER, DECIMAL, TEXT, BOOLEAN)}
UNKNOWN = Prim("?")   # a type we couldn't work out (already reported); fits anywhere


class ListType(Type):
    _cache: Dict[int, "ListType"] = {}

    def __init__(self, elem: Type):
        self.elem = elem

    def show(self) -> str:
        return f"list of {self.elem.show()}"

    def __eq__(self, other):
        return isinstance(other, ListType) and other.elem == self.elem

    def __hash__(self):
        return hash(("list", hash(self.elem)))


class StructType(Type):
    def __init__(self, name: str):
        self.name = name
        self.fields: List[str] = []
        self.field_types: List[Type] = []
        self.cid = 0

    def field_index(self, name: str) -> int:
        return self.fields.index(name) if name in self.fields else -1


class EnumType(Type):
    def __init__(self, name: str):
        self.name = name
        self.variants: List[str] = []
        self.payloads: List[List[Type]] = []
        self.cid = 0

    def tag(self, variant: str) -> int:
        return self.variants.index(variant) if variant in self.variants else -1


def same(a: Optional[Type], b: Optional[Type]) -> bool:
    return a is not None and b is not None and (a is b or a == b)
