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


class Hole(Type):
    """A type not known yet, like the items of `let names = []`.

    It is filled in by the first thing that needs a particular type (`add "Ann" to names`),
    the way Rust infers types. `node` is where it came from, for the error if it never is.
    """
    name = "?"

    def __init__(self, node=None):
        self.node = node
        self.found: Optional[Type] = None

    def show(self) -> str:
        t = deref(self)
        return "?" if t is self else t.show()


def deref(t: Optional[Type]) -> Optional[Type]:
    while isinstance(t, Hole) and t.found is not None:
        t = t.found
    return t


class ListType(Type):
    def __init__(self, elem: Type):
        self._elem = elem

    @property
    def elem(self) -> Type:
        return deref(self._elem)

    def show(self) -> str:
        return f"list of {self.elem.show()}"

    def __eq__(self, other):
        return isinstance(other, ListType) and same(other.elem, self.elem)

    def __hash__(self):
        return hash("list")


class DictType(Type):
    """`dictionary of Text to Number`: values looked up by a key (Text or Number)."""

    def __init__(self, key: Type, value: Type):
        self._key = key
        self._value = value

    @property
    def key(self) -> Type:
        return deref(self._key)

    @property
    def value(self) -> Type:
        return deref(self._value)

    def show(self) -> str:
        return f"dictionary of {self.key.show()} to {self.value.show()}"

    def __eq__(self, other):
        return isinstance(other, DictType) and same(other.key, self.key) and same(other.value, self.value)

    def __hash__(self):
        return hash("dictionary")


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
    """Are these the same type? A not-yet-known type (Hole) becomes the other one."""
    a, b = deref(a), deref(b)
    if a is None or b is None:
        return False
    if a is b:
        return True
    if isinstance(a, Hole):
        if not occurs(a, b):
            a.found = b
            return True
        return False
    if isinstance(b, Hole):
        return same(b, a)
    if isinstance(a, ListType) and isinstance(b, ListType):
        return same(a.elem, b.elem)
    if isinstance(a, DictType) and isinstance(b, DictType):
        return same(a.key, b.key) and same(a.value, b.value)
    return False


def occurs(h: Hole, t: Type) -> bool:
    t = deref(t)
    if t is h:
        return True
    if isinstance(t, ListType):
        return occurs(h, t.elem)
    if isinstance(t, DictType):
        return occurs(h, t.key) or occurs(h, t.value)
    return False


def unresolved(t: Optional[Type]) -> Optional[Hole]:
    """The first still-unknown part of a type, if any."""
    t = deref(t)
    if isinstance(t, Hole):
        return t
    if isinstance(t, ListType):
        return unresolved(t.elem)
    if isinstance(t, DictType):
        return unresolved(t.key) or unresolved(t.value)
    return None


def settle(t):
    """The final type, with every Hole replaced by what it turned out to be."""
    t = deref(t)
    if isinstance(t, ListType):
        e = settle(t.elem)
        return t if e is t._elem else ListType(e)
    if isinstance(t, DictType):
        k, v = settle(t.key), settle(t.value)
        return t if (k is t._key and v is t._value) else DictType(k, v)
    return t
