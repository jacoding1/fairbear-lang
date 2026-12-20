"""The Fairbear syntax tree.

The parser builds these nodes; the checker fills in `ty` (the static type)
and resolution details; the interpreter and the C generator walk them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Union


@dataclass
class Node:
    line: int
    col: int


# ---------------------------------------------------------------- types ----
@dataclass
class TypeRef(Node):
    name: str                       # "Number", "Point", ... or "list" / "dictionary"
    elem: Optional["TypeRef"] = None  # element type for lists, value type for dictionaries
    key: Optional["TypeRef"] = None   # key type for dictionaries

    def show(self) -> str:
        if self.name == "list":
            return f"list of {self.elem.show()}"
        if self.name == "dictionary":
            return f"dictionary of {self.key.show()} to {self.elem.show()}"
        return self.name


# ---------------------------------------------------------- expressions ----
@dataclass
class Expr(Node):
    def __post_init__(self):
        self.ty = None   # filled in by the checker


@dataclass
class IntLit(Expr):
    value: int


@dataclass
class DecLit(Expr):
    value: float


@dataclass
class BoolLit(Expr):
    value: bool


@dataclass
class TextLit(Expr):
    parts: List[Union[str, Expr]]   # interpolated text: "Hi {name}!"


@dataclass
class ListLit(Expr):
    items: List[Expr]


@dataclass
class Problem(Expr):
    """`the problem`: what went wrong, inside `if it fails:`."""


@dataclass
class DictLit(Expr):
    keys: List[Expr]
    values: List[Expr]


@dataclass
class Name(Expr):
    name: str
    # checker: kind = "var" | "variant"; variant = (EnumType, tag)


@dataclass
class Unary(Expr):
    op: str        # "neg" | "not"
    operand: Expr


@dataclass
class Binary(Expr):
    op: str        # + - * / mod == != < > <= >= and or contains
    left: Expr
    right: Expr
    word: str = ""  # how the learner wrote it, for messages


@dataclass
class Call(Expr):
    callee: Expr   # Name or Field (Enum.Variant)
    args: List[Expr]
    labels: List[Name] = field(default_factory=list)
    # checker: kind = "func" | "struct" | "variant" | "builtin"


@dataclass
class Field(Expr):
    obj: Expr
    name: str
    # checker: kind = "field" (index) | "variant"


@dataclass
class Index(Expr):
    obj: Expr
    index: Expr


@dataclass
class Length(Expr):
    operand: Expr


@dataclass
class Ask(Expr):
    kind: str            # "text" | "number" | "decimal"
    prompt: Optional[Expr]


@dataclass
class Random(Expr):
    low: Expr
    high: Expr


@dataclass
class Convert(Expr):
    """Inserted by the checker: Number -> Decimal, or anything -> Text."""
    to: str              # "decimal" | "text"
    operand: Expr


# ----------------------------------------------------------- statements ----
@dataclass
class Stmt(Node):
    pass


@dataclass
class Let(Stmt):
    ty: object = field(init=False, repr=False, compare=False)
    name: str
    type_ref: Optional[TypeRef]
    value: Optional[Expr]
    constant: bool = False
    was_read: bool = field(default=False, init=False, repr=False, compare=False)
    was_changed: bool = field(default=False, init=False, repr=False, compare=False)


@dataclass
class Assign(Stmt):
    target: Expr
    value: Expr


@dataclass
class Print(Stmt):
    value: Optional[Expr]
    newline: bool = True


@dataclass
class If(Stmt):
    branches: List[Tuple[Expr, List[Stmt]]]
    else_body: Optional[List[Stmt]]


@dataclass
class While(Stmt):
    cond: Expr
    body: List[Stmt]


@dataclass
class Repeat(Stmt):
    count: Optional[Expr]       # None = forever
    body: List[Stmt]


@dataclass
class ForRange(Stmt):
    var: str
    start: Expr
    end: Expr
    down: bool
    body: List[Stmt]


@dataclass
class ForEach(Stmt):
    elem_ty: object = field(init=False, repr=False, compare=False)
    var: str
    iterable: Expr
    body: List[Stmt]
    position: Optional[str] = None


@dataclass
class Pattern(Node):
    kind: str                         # "variant" | "literal"
    name: str = ""                    # variant name
    enum_name: Optional[str] = None   # if written as Enum.Variant
    binds: List[str] = field(default_factory=list)
    literal: Optional[Expr] = None


@dataclass
class Match(Stmt):
    subject: Expr
    cases: List[Tuple[Pattern, List[Stmt]]]
    otherwise: Optional[List[Stmt]]
    exhaustive: bool = field(default=False, init=False, repr=False, compare=False)


@dataclass
class Return(Stmt):
    value: Optional[Expr]


@dataclass
class Stop(Stmt):
    pass


@dataclass
class Try(Stmt):
    body: List[Stmt]
    fails: List[Stmt]               # the `if it fails:` block


@dataclass
class Expect(Stmt):
    cond: Expr


@dataclass
class Fail(Stmt):
    value: Expr                     # the problem, as Text


@dataclass
class Skip(Stmt):
    pass


@dataclass
class ExprStmt(Stmt):
    expr: Expr


@dataclass
class AddTo(Stmt):
    value: Expr
    target: Expr


@dataclass
class Remove(Stmt):
    target: Expr
    index: Optional[Expr] = None     # remove item N from xs
    value: Optional[Expr] = None     # remove "x" from xs


@dataclass
class ListOp(Stmt):
    op: str        # "sort" | "reverse"
    target: Expr


# ------------------------------------------------------------ top level ----
@dataclass
class Param(Node):
    name: str
    type_ref: TypeRef


@dataclass
class FuncDef(Node):
    name: str
    params: List[Param]
    ret: Optional[TypeRef]
    body: List[Stmt]


@dataclass
class StructDef(Node):
    name: str
    fields: List[Param]


@dataclass
class Variant(Node):
    name: str
    payload: List[TypeRef]


@dataclass
class EnumDef(Node):
    name: str
    variants: List[Variant]


@dataclass
class Use(Node):
    path: str


@dataclass
class Test(Node):
    name: str
    body: List[Stmt]


@dataclass
class Program(Node):
    functions: List[FuncDef]
    structs: List[StructDef]
    enums: List[EnumDef]
    main: List[Stmt]
    uses: List[Use] = field(default_factory=list)
    tests: List[Test] = field(default_factory=list)
    warnings: list = field(default_factory=list, init=False, repr=False, compare=False)
