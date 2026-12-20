"""Tree-walking interpreter: runs a checked Fairbear program directly.

This is the zero-setup path: `fairbear run hello.farrin` works with nothing
but Python installed. Its behaviour must match the native C backend exactly
(same output, same runtime error messages, same random numbers for a given
FAIRBEAR_SEED); the test suite runs every program through both and compares.

Fairbear values have *value semantics*: storing a list or structure in a
second place makes an independent copy, so changing one never secretly
changes another. The interpreter copies on store; the C backend gets the
same behaviour cheaply with reference counting + copy-on-write.
"""

from __future__ import annotations

import math
import os
import sys
import threading
import time
from typing import Dict, List

from . import nodes as N
from .diagnostics import FairbearRuntimeError
from . import graphics as G
from .checker import GFX_BUILTINS
from .types import BOOLEAN, DECIMAL, NUMBER, TEXT, DictType, EnumType, ListType, StructType, Type

GFX_NAMES = set(GFX_BUILTINS)

INT_MIN = -(2 ** 63)
INT_MAX = 2 ** 63 - 1
MAX_DEPTH = 10000
MASK = (1 << 64) - 1
WS = " \t\n\r\v\f"


# ------------------------------------------------------------------ values --
class FbList:
    __slots__ = ("items",)

    def __init__(self, items):
        self.items = items

    def __eq__(self, other):
        return isinstance(other, FbList) and self.items == other.items


class FbDict:
    """A dictionary. `items` is a Python dict, which keeps the order keys were added."""
    __slots__ = ("items",)

    def __init__(self, items):
        self.items = items

    def __eq__(self, other):
        return isinstance(other, FbDict) and self.items == other.items


class FbRecord:
    __slots__ = ("type", "fields")

    def __init__(self, type_, fields):
        self.type = type_
        self.fields = fields

    def __eq__(self, other):
        return isinstance(other, FbRecord) and other.type is self.type and self.fields == other.fields


class FbVariant:
    __slots__ = ("type", "tag", "fields")

    def __init__(self, type_, tag, fields):
        self.type = type_
        self.tag = tag
        self.fields = fields

    def __eq__(self, other):
        return (isinstance(other, FbVariant) and other.type is self.type
                and other.tag == self.tag and self.fields == other.fields)


def store(v):
    """Copy-on-store: give the new owner its own top-level container."""
    if isinstance(v, FbList):
        return FbList(list(v.items))
    if isinstance(v, FbDict):
        return FbDict(dict(v.items))
    if isinstance(v, FbRecord):
        return FbRecord(v.type, list(v.fields))
    return v


# -------------------------------------------------------------- formatting --
def fmt_decimal(d: float) -> str:
    if d != d:
        return "nan"
    if d == math.inf:
        return "infinity"
    if d == -math.inf:
        return "-infinity"
    if d == 0:
        return "0"
    for precision in (15, 16, 17):    # shortest form that reads back exactly
        s = "%.*g" % (precision, d)
        if float(s) == d:
            break
    return s


def quote_text(s: str) -> str:
    out = ['"']
    for ch in s:
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\x00":
            out.append("\\0")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def fmt(v, nested: bool = False) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        return fmt_decimal(v)
    if isinstance(v, str):
        return quote_text(v) if nested else v
    if isinstance(v, FbList):
        return "[" + ", ".join(fmt(x, True) for x in v.items) + "]"
    if isinstance(v, FbDict):
        return "{" + ", ".join(f"{fmt(k, True)}: {fmt(x, True)}" for k, x in v.items.items()) + "}"
    if isinstance(v, FbRecord):
        inner = ", ".join(f"{n}: {fmt(x, True)}" for n, x in zip(v.type.fields, v.fields))
        return f"{v.type.name}({inner})"
    if isinstance(v, FbVariant):
        name = v.type.variants[v.tag]
        if not v.fields:
            return name
        return name + "(" + ", ".join(fmt(x, True) for x in v.fields) + ")"
    if v is None:
        return "nothing"
    return str(v)


# ------------------------------------------------------- shared text rules --
def parse_whole(s: str):
    t = s.strip(WS)
    body = t[1:] if t[:1] in "+-" else t
    if not body or not body.isascii() or not body.isdigit():
        return None
    v = int(t)
    if v < INT_MIN or v > INT_MAX:
        return None
    return v


def parse_decimal(s: str):
    t = s.strip(WS)
    i, n = 0, len(t)
    if i < n and t[i] in "+-":
        i += 1
    digits = 0
    while i < n and "0" <= t[i] <= "9":
        i += 1
        digits += 1
    if i < n and t[i] == ".":
        i += 1
        while i < n and "0" <= t[i] <= "9":
            i += 1
            digits += 1
    if digits == 0:
        return None
    if i < n and t[i] in "eE":
        i += 1
        if i < n and t[i] in "+-":
            i += 1
        ed = 0
        while i < n and "0" <= t[i] <= "9":
            i += 1
            ed += 1
        if ed == 0:
            return None
    if i != n:
        return None
    return float(t)


def decimals_text(d: float, places: int) -> str:
    """Show d with exactly `places` decimals, rounding the number *as Fairbear
    prints it* (2.675 -> "2.68"), halves away from zero. Pure digit-string
    arithmetic, mirrored exactly by fb_decimals() in the C runtime."""
    if d != d or d in (math.inf, -math.inf):
        return fmt_decimal(d)
    neg = d < 0
    a = -d if neg else d
    if a == 0:
        digits, exp = "0", 0
    else:
        for p in (14, 15, 16):            # shortest form that reads back exactly
            s = "%.*e" % (p, a)
            if float(s) == a:
                break
        mant, e_part = s.split("e")
        digits = mant.replace(".", "").rstrip("0") or "0"
        exp = int(e_part)
    k = exp + 1 + places                  # how many digits to keep
    if k <= 0:
        r = "1" if (k == 0 and digits[0] >= "5") else "0"
    elif k >= len(digits):
        r = digits + "0" * (k - len(digits))
    else:
        r = list(digits[:k])
        if digits[k] >= "5":              # round half away from zero, with carry
            i = k - 1
            while i >= 0 and r[i] == "9":
                r[i] = "0"
                i -= 1
            if i >= 0:
                r[i] = chr(ord(r[i]) + 1)
            else:
                r.insert(0, "1")
        r = "".join(r)
    r = r.rjust(places + 1, "0")
    out = r[:len(r) - places] + ("." + r[len(r) - places:] if places else "")
    if neg and any(c not in "0." for c in out):
        out = "-" + out
    return out


def round_half_away(d: float) -> int:
    """Round half away from zero, exactly like C's round()."""
    if d >= 0:
        fl = math.floor(d)
        return fl + (1 if d - fl >= 0.5 else 0)
    fl = math.floor(-d)
    return -(fl + (1 if -d - fl >= 0.5 else 0))


def ascii_case(s: str, upper: bool) -> str:
    if upper:
        return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


# ------------------------------------------------------------ control flow --
class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class StopSignal(Exception):
    pass


class SkipSignal(Exception):
    pass


class EndProgram(Exception):
    pass


class ProgramExit(Exception):
    """exit(code): end the whole program right away (never caught by `try`)."""
    def __init__(self, code: int):
        self.code = code


# ------------------------------------------------------------ files / time --
def read_text_file(path: str):
    """The text of a file, or an error message. Mirrors fb_read_file() in the C runtime:
    UTF-8 only, a leading BOM is dropped, Windows line endings become plain new lines."""
    if "\x00" in path:          # can't be part of a real file name (same as the C runtime)
        return None, f"I couldn't find the file {quote_text(path)}."
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except FileNotFoundError:
        return None, f"I couldn't find the file {quote_text(path)}."
    except OSError:
        return None, f"I couldn't read the file {quote_text(path)}."
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return None, f"The file {quote_text(path)} isn't plain text (UTF-8)."
    return text.replace("\r\n", "\n"), None


def split_lines(text: str):
    if text == "":
        return []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def fake_now():
    """FAIRBEAR_NOW="2026-12-19 14:05:09" pins the clock (for tests)."""
    s = os.environ.get("FAIRBEAR_NOW", "")
    if len(s) == 19 and s[4] == "-" and s[10] == " ":
        return s[:10], s[11:]
    return None


class Interpreter:
    def __init__(self, prog: N.Program, out=None, inp=None, args=None):
        self.prog = prog
        self.before_statement = None
        # every Text is valid UTF-8: broken bytes in arguments become U+FFFD (like the C runtime)
        self.args = [a.encode("utf-8", "surrogateescape").decode("utf-8", "replace") for a in (args or [])]
        self.started = time.perf_counter()
        self.out = out or sys.stdout
        self.inp = inp or sys.stdin
        self.funcs = {f.name: f for f in prog.functions}
        self.depth = 0
        self.problems: List[str] = []      # what went wrong, for `the problem` in `if it fails:`
        seed = os.environ.get("FAIRBEAR_SEED")
        if seed is not None and seed.strip().lstrip("-").isdigit():
            self.rng = int(seed) & MASK
        else:
            self.rng = (time.time_ns() ^ (os.getpid() << 16)) & MASK

    # ------------------------------------------------------------- helpers
    def fail(self, node, msg):
        raise FairbearRuntimeError(node.line, msg)

    def check_int(self, node, v: int) -> int:
        if v < INT_MIN or v > INT_MAX:
            self.fail(node, "This number got too big for a Number (the limit is 9223372036854775807).")
        return v

    def next_random(self) -> int:
        self.rng = (self.rng + 0x9E3779B97F4A7C15) & MASK
        z = self.rng
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK
        return z ^ (z >> 31)

    def default(self, t: Type):
        if t is NUMBER:
            return 0
        if t is DECIMAL:
            return 0.0
        if t is TEXT:
            return ""
        if t is BOOLEAN:
            return False
        if isinstance(t, ListType):
            return FbList([])
        if isinstance(t, DictType):
            return FbDict({})
        if isinstance(t, StructType):
            return FbRecord(t, [self.default(ft) for ft in t.field_types])
        if isinstance(t, EnumType):
            return FbVariant(t, 0, tuple(self.default(pt) for pt in t.payloads[0]))
        return None

    # --------------------------------------------------------------- run
    def run(self):
        frame: Dict[str, object] = {}
        try:
            self.exec_block(self.prog.main, frame)
        except EndProgram:
            pass
        except ReturnSignal:
            pass
        self.out.flush()
        self.save_screenshot()

    def call(self, node, f: N.FuncDef, args):
        self.depth += 1
        if self.depth > MAX_DEPTH:
            self.fail(f, f"Functions called each other more than {MAX_DEPTH} times deep. "
                            f"Does '{f.name}' keep calling itself without stopping?")
        frame = {p.name: store(a) for p, a in zip(f.params, args)}
        try:
            self.exec_block(f.body, frame)
            result = None
        except ReturnSignal as r:
            result = r.value
        self.depth -= 1
        return result

    # ---------------------------------------------------------- statements
    def exec_block(self, body: List[N.Stmt], frame):
        for s in body:
            if self.before_statement is not None:
                self.before_statement(s, frame)
            getattr(self, "s_" + type(s).__name__)(s, frame)

    def s_Let(self, s: N.Let, f):
        if s.value is None:
            f[s.name] = self.default(s.ty)
        else:
            f[s.name] = store(self.eval(s.value, f))

    def s_Assign(self, s: N.Assign, f):
        value = store(self.eval(s.value, f))
        self.assign(s.target, value, f)

    def assign(self, target, value, f):
        if isinstance(target, N.Name):
            f[target.name] = value
            return
        cont, key = self.place(target, f, create=True)
        cont[key] = value

    def place(self, t, f, create=False):
        """Find (container, key) for a field/list item/dictionary entry, copying nested
        levels so that changing them can never affect a different variable.
        `create`: a missing dictionary key may be added (only when it is being set)."""
        if isinstance(t, N.Field):
            obj = self.owned(t.obj, f)
            return obj.fields, t.index
        obj = self.owned(t.obj, f)
        idx = self.eval(t.index, f)
        if isinstance(obj, FbDict):
            if not create and idx not in obj.items:
                self.missing_key(t, idx)
            return obj.items, idx
        return obj.items, self.list_pos(t, idx, len(obj.items))

    def missing_key(self, node, key):
        self.fail(node, f"There is no {fmt(key, True)} in this dictionary.")

    def owned(self, t, f):
        if isinstance(t, N.Name):
            return f[t.name]
        cont, key = self.place(t, f)
        v = store(cont[key])
        cont[key] = v
        return v

    def list_pos(self, node, idx: int, n: int) -> int:
        if idx < 1 or idx > n:
            if idx < 1:
                self.fail(node, f"There is no item {idx}. Positions start at 1, so the first item is item 1.")
            if n == 0:
                self.fail(node, f"You asked for item {idx}, but the list is empty.")
            self.fail(node, f"You asked for item {idx}, but the list only has {n} item{'s' if n != 1 else ''}.")
        return idx - 1

    def target_value(self, t, f):
        if isinstance(t, N.Name):
            return f[t.name]
        return self.owned(t, f)

    def s_Print(self, s: N.Print, f):
        text = "" if s.value is None else fmt(self.eval(s.value, f))
        self.out.write(text + ("\n" if s.newline else ""))

    def s_If(self, s: N.If, f):
        for cond, body in s.branches:
            if self.eval(cond, f):
                self.exec_block(body, f)
                return
        if s.else_body is not None:
            self.exec_block(s.else_body, f)

    def loop_body(self, body, f) -> bool:
        """Run one round. Returns False if the loop should stop."""
        try:
            self.exec_block(body, f)
        except SkipSignal:
            pass
        except StopSignal:
            return False
        return True

    def s_While(self, s: N.While, f):
        while self.eval(s.cond, f):
            if not self.loop_body(s.body, f):
                break

    def s_Repeat(self, s: N.Repeat, f):
        if s.count is None:
            while self.loop_body(s.body, f):
                pass
            return
        n = self.eval(s.count, f)
        i = 0
        while i < n:
            if not self.loop_body(s.body, f):
                break
            i += 1

    def s_ForRange(self, s: N.ForRange, f):
        a = self.eval(s.start, f)
        b = self.eval(s.end, f)
        if (a > b and not s.down) or (a < b and s.down):
            return
        i = a
        while True:
            f[s.var] = i
            if not self.loop_body(s.body, f):
                break
            if i == b:
                break
            i = i - 1 if s.down else i + 1

    def s_ForEach(self, s: N.ForEach, f):
        it = self.eval(s.iterable, f)
        items = list(it) if isinstance(it, str) else list(it.items)   # a dictionary gives its keys
        for position, x in enumerate(items, 1):
            f[s.var] = store(x)
            if s.position:
                f[s.position] = position
            if not self.loop_body(s.body, f):
                break

    def s_Match(self, s: N.Match, f):
        v = self.eval(s.subject, f)
        if isinstance(v, FbVariant):
            for pat, body in s.cases:
                if getattr(pat, "tag", -1) == v.tag:
                    for name, x in zip(pat.binds, v.fields):
                        f[name] = store(x)
                    self.exec_block(body, f)
                    return
        else:
            for pat, body in s.cases:
                if self.eval(pat.literal, f) == v:
                    self.exec_block(body, f)
                    return
        if s.otherwise is not None:
            self.exec_block(s.otherwise, f)

    def s_Return(self, s: N.Return, f):
        if s.value is None and getattr(self, "depth", 0) == 0:
            raise EndProgram()
        raise ReturnSignal(None if s.value is None else self.eval(s.value, f))

    def s_Try(self, s: N.Try, f):
        depth = self.depth
        try:
            self.exec_block(s.body, f)
            return
        except FairbearRuntimeError as err:
            self.depth = depth            # calls that were cut short
            problem = err.message
        self.problems.append(problem)
        try:
            self.exec_block(s.fails, f)
        finally:
            self.problems.pop()

    def s_Expect(self, s: N.Expect, f):
        cond = s.cond
        if isinstance(cond, N.Binary) and cond.op == "==":
            actual = self.eval(cond.left, f)
            expected = self.eval(cond.right, f)
            if actual != expected:
                self.fail(s, f"Expected: {fmt(expected, True)}; actual: {fmt(actual, True)}")
        elif not self.eval(cond, f):
            self.fail(s, "Expected: true; actual: false")

    def s_Fail(self, s: N.Fail, f):
        self.fail(s, self.eval(s.value, f))

    def e_Problem(self, e, f):
        return self.problems[-1]

    def s_Stop(self, s, f):
        raise StopSignal()

    def s_Skip(self, s, f):
        raise SkipSignal()

    def s_ExprStmt(self, s: N.ExprStmt, f):
        self.eval(s.expr, f)

    def s_AddTo(self, s: N.AddTo, f):
        value = store(self.eval(s.value, f))
        self.target_value(s.target, f).items.append(value)

    def s_Remove(self, s: N.Remove, f):
        if s.index is not None:
            idx = self.eval(s.index, f)
            lst = self.target_value(s.target, f)
            del lst.items[self.list_pos(s, idx, len(lst.items))]
            return
        value = self.eval(s.value, f)
        lst = self.target_value(s.target, f)
        if isinstance(lst, FbDict):
            lst.items.pop(value, None)
            return
        for i, x in enumerate(lst.items):
            if x == value:
                del lst.items[i]
                return

    def s_ListOp(self, s: N.ListOp, f):
        lst = self.target_value(s.target, f)
        if s.op == "sort":
            lst.items.sort()
        else:
            lst.items.reverse()

    # ---------------------------------------------------------- expressions
    def eval(self, e: N.Expr, f):
        return getattr(self, "e_" + type(e).__name__)(e, f)

    def e_IntLit(self, e, f):
        return e.value

    def e_DecLit(self, e, f):
        return e.value

    def e_BoolLit(self, e, f):
        return e.value

    def e_TextLit(self, e: N.TextLit, f):
        if len(e.parts) == 1 and isinstance(e.parts[0], str):
            return e.parts[0]
        return "".join(p if isinstance(p, str) else self.eval(p, f) for p in e.parts)

    def e_ListLit(self, e: N.ListLit, f):
        return FbList([store(self.eval(x, f)) for x in e.items])

    def e_DictLit(self, e: N.DictLit, f):
        d = {}
        for k, v in zip(e.keys, e.values):
            key = self.eval(k, f)
            d[key] = store(self.eval(v, f))
        return FbDict(d)

    def e_Name(self, e: N.Name, f):
        if e.kind == "var":
            return f[e.name]
        return FbVariant(e.enum_type, e.tag, ())

    def e_Convert(self, e: N.Convert, f):
        v = self.eval(e.operand, f)
        if e.to == "decimal":
            return float(v)
        return fmt(v)

    def e_Field(self, e: N.Field, f):
        if e.kind == "variant":
            return FbVariant(e.enum_type, e.tag, ())
        return self.eval(e.obj, f).fields[e.index]

    def e_Index(self, e: N.Index, f):
        obj = self.eval(e.obj, f)
        idx = self.eval(e.index, f)
        if isinstance(obj, str):
            n = len(obj)
            if idx < 1 or idx > n:
                if idx < 1:
                    self.fail(e, f"There is no letter {idx}. Positions start at 1, so the first letter is letter 1.")
                self.fail(e, f"You asked for letter {idx}, but the text only has {n} letter{'s' if n != 1 else ''}.")
            return obj[idx - 1]
        if isinstance(obj, FbDict):
            if idx not in obj.items:
                self.missing_key(e, idx)
            return obj.items[idx]
        return obj.items[self.list_pos(e, idx, len(obj.items))]

    def e_Length(self, e: N.Length, f):
        v = self.eval(e.operand, f)
        return len(v) if isinstance(v, str) else len(v.items)

    def e_Ask(self, e: N.Ask, f):
        prompt = None if e.prompt is None else self.eval(e.prompt, f)
        while True:
            if prompt:
                self.out.write(prompt if prompt.endswith((" ", "\n")) else prompt + " ")
            self.out.flush()
            line = self.inp.readline()
            if line == "":
                self.fail(e, "There was no more input to read.")
            line = line.rstrip("\n").rstrip("\r")
            if e.kind == "text":
                return line
            if e.kind == "number":
                v = parse_whole(line)
                if v is not None:
                    return v
                self.out.write("Please type a whole number, like 42.\n")
            else:
                v = parse_decimal(line)
                if v is not None:
                    return v
                self.out.write("Please type a number, like 3.5.\n")

    def e_Random(self, e: N.Random, f):
        lo = self.eval(e.low, f)
        hi = self.eval(e.high, f)
        if lo > hi:
            self.fail(e, f"A random number from {lo} to {hi} is impossible: the first number must not be bigger.")
        span = (hi - lo + 1) & MASK
        r = self.next_random()
        if span == 0:
            v = r
            return v - (1 << 64) if v > INT_MAX else v
        return lo + (r % span)

    def e_Unary(self, e: N.Unary, f):
        v = self.eval(e.operand, f)
        if e.op == "not":
            return not v
        if isinstance(v, float):
            return -v
        return self.check_int(e, -v)

    def e_Binary(self, e: N.Binary, f):
        op = e.op
        if op == "and":
            return bool(self.eval(e.left, f)) and bool(self.eval(e.right, f))
        if op == "or":
            return bool(self.eval(e.left, f)) or bool(self.eval(e.right, f))
        a = self.eval(e.left, f)
        b = self.eval(e.right, f)
        if op == "+":
            kind = getattr(e, "kind", "number")
            if kind == "text":
                return a + b
            if kind == "list":
                return FbList(list(a.items) + list(b.items))
            if kind == "decimal":
                return a + b
            return self.check_int(e, a + b)
        if op == "-":
            return a - b if isinstance(a, float) else self.check_int(e, a - b)
        if op == "*":
            return a * b if isinstance(a, float) else self.check_int(e, a * b)
        if op == "/":
            if b == 0:
                self.fail(e, "You can't divide by zero.")
            return a / b
        if op == "mod":
            if b == 0:
                self.fail(e, "You can't divide by zero (mod 0 has no answer).")
            return a % b
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
        if op == "<":
            return a < b
        if op == ">":
            return a > b
        if op == "<=":
            return a <= b
        if op == ">=":
            return a >= b
        if op == "contains":
            if isinstance(a, str):
                return b in a
            return any(x == b for x in a.items)
        if op == "has":
            return b in a.items
        raise AssertionError(op)

    def e_Call(self, e: N.Call, f):
        args = [self.eval(a, f) for a in e.args]
        kind = e.kind
        if kind == "func":
            return self.call(e, self.funcs[e.callee.name], args)
        if kind == "struct":
            st = e.struct_type
            if not args:
                return self.default(st)
            return FbRecord(st, [store(args[src]) if src is not None else self.default(ft)
                                 for src, ft in zip(e.field_sources, st.field_types)])
        if kind == "variant":
            return FbVariant(e.enum_type, e.tag, tuple(store(a) for a in args))
        return self.builtin(e, e.builtin, args)

    def to_whole(self, e, d: float, how) -> int:
        if d != d or d in (math.inf, -math.inf):
            self.fail(e, "This Decimal is too big (or not a number) to turn into a whole Number.")
        r = int(how(d))
        if r < INT_MIN or r > INT_MAX:
            self.fail(e, "This Decimal is too big (or not a number) to turn into a whole Number.")
        return r

    # ------------------------------------------------------------ graphics
    def gfx_state(self, e):
        if getattr(self, "gfx", None) is None:
            self.gfx_init(e, G.DEFAULT_WIDTH, G.DEFAULT_HEIGHT, "Fairbear")
        return self.gfx

    def gfx_init(self, e, w, h, title):
        if not os.environ.get("FAIRBEAR_HEADLESS") == "1":
            self.fail(e, "Graphics windows need the native build of your program. Install a C compiler "
                         "(the easiest way: python -m pip install ziglang) and run it again.")
        self.gfx = G.Screen(w, h)
        self.keys = [False] * len(G.KEYS)
        self.prev_keys = [False] * len(G.KEYS)
        self.mouse = [0, 0, False, False]       # x, y, down, down last frame
        self.frame = 0
        lim = os.environ.get("FAIRBEAR_FRAMES", "")
        self.frame_limit = int(lim) if lim.strip().lstrip("-").isdigit() else -1
        self.script = G.InputScript(os.environ.get("FAIRBEAR_INPUT"))
        self.script_pos = 0
        self.apply_script()

    def apply_script(self):
        ev = self.script.events
        while self.script_pos < len(ev) and ev[self.script_pos][0] <= self.frame:
            frame, parts = ev[self.script_pos]
            if frame == self.frame:
                what = parts[0]
                arg = parts[1] if len(parts) > 1 else ""
                if what in ("press", "release") and arg in G.KEY_INDEX:
                    self.keys[G.KEY_INDEX[arg]] = what == "press"
                elif what == "mouse":
                    self.mouse[0] = int(arg) if arg.lstrip("-").isdigit() else 0
                    y = parts[2] if len(parts) > 2 else "0"
                    self.mouse[1] = int(y) if y.lstrip("-").isdigit() else 0
                elif what == "down":
                    self.mouse[2] = True
                elif what == "up":
                    self.mouse[2] = False
            self.script_pos += 1

    def color(self, e, text):
        v = G.color_value(text)
        if v is None:
            self.fail(e, f"I don't know the color {quote_text(text)}. Try a name like \"red\" or \"sky blue\", "
                         f"or rgb(255, 0, 0).")
        return G.color_bytes(v)

    def key(self, e, text):
        k = G.key_index(text)
        if k is None:
            self.fail(e, f"I don't know the key {quote_text(text)}. Keys are letters, digits, \"left\", \"right\", "
                         f"\"up\", \"down\", \"space\", \"enter\", \"escape\" and \"shift\".")
        return k

    def gfx_builtin(self, e, name, args):
        if name == "window":
            if getattr(self, "gfx", None) is not None:
                self.fail(e, "The window is already open. Call window(...) before drawing anything.")
            w, h = G.px(args[0]), G.px(args[1])
            if w < 1 or h < 1 or w > G.MAX_SIZE or h > G.MAX_SIZE:
                self.fail(e, f"A window must be between 1 and {G.MAX_SIZE} pixels wide and tall, not {w} by {h}.")
            self.gfx_init(e, w, h, args[2])
            return None
        if name == "rgb":
            return G.rgb_text(*args)
        if name == "distance":
            x0, y0, x1, y1 = args
            return math.sqrt((x1 - x0) * (x1 - x0) + (y1 - y0) * (y1 - y0))
        if name == "beep":
            return None
        if name == "play_note":
            if G.note_frequency(args[0]) is None:
                self.fail(e, f"I don't know the note {quote_text(args[0])}. Notes look like \"C4\", \"F#3\" or \"Bb5\".")
            return None
        if name == "wait":
            secs = args[0]
            self.out.flush()
            if secs == secs and secs > 0 and os.environ.get("FAIRBEAR_HEADLESS") != "1":
                time.sleep(min(secs, 3600))
            return None
        if name in ("background", "circle", "rectangle", "line", "triangle", "write"):
            c = self.color(e, args[-1])
            s = self.gfx_state(e)
            if name == "background":
                s.background(c)
            elif name == "circle":
                s.circle(G.px(args[0]), G.px(args[1]), G.px(args[2]), c)
            elif name == "rectangle":
                s.rectangle(*[G.px(a) for a in args[:4]], c)
            elif name == "line":
                s.line(*[G.px(a) for a in args[:4]], c)
            elif name == "triangle":
                s.triangle(*[G.px(a) for a in args[:6]], c)
            else:
                s.write(args[0], G.px(args[1]), G.px(args[2]), G.px(args[3]), c)
            return None
        if name in ("key_down", "key_pressed"):
            k = self.key(e, args[0])
            self.gfx_state(e)
            return self.keys[k] and (name == "key_down" or not self.prev_keys[k])
        self.gfx_state(e)
        if name == "next_frame":
            self.frame += 1
            if self.frame_limit >= 0 and self.frame >= self.frame_limit:
                raise EndProgram()
            self.prev_keys = list(self.keys)
            self.mouse[3] = self.mouse[2]
            self.apply_script()
            return None
        if name == "mouse_x":
            return self.mouse[0]
        if name == "mouse_y":
            return self.mouse[1]
        if name == "mouse_down":
            return self.mouse[2]
        if name == "mouse_clicked":
            return self.mouse[2] and not self.mouse[3]
        raise AssertionError(name)

    def save_screenshot(self):
        path = os.environ.get("FAIRBEAR_SCREENSHOT")
        if path and getattr(self, "gfx", None) is not None:
            with open(path, "wb") as fh:
                fh.write(self.gfx.ppm())

    def builtin(self, e, name, args):
        if name in GFX_NAMES:
            return self.gfx_builtin(e, name, args)
        if name == "round":
            return self.to_whole(e, args[0], round_half_away)
        if name == "floor":
            return self.to_whole(e, args[0], math.floor)
        if name == "ceiling":
            return self.to_whole(e, args[0], math.ceil)
        if name == "abs":
            v = args[0]
            return abs(v) if isinstance(v, float) else self.check_int(e, abs(v))
        if name == "sqrt":
            if args[0] < 0:
                self.fail(e, "You can't take the square root of a negative number.")
            return math.sqrt(args[0])
        if name == "min":
            return args[0] if args[0] <= args[1] else args[1]
        if name == "max":
            return args[0] if args[0] >= args[1] else args[1]
        if name == "power":
            a, b = args
            if isinstance(a, float):
                try:
                    return math.pow(a, b)
                except ValueError:
                    return math.nan
                except OverflowError:
                    odd = b == int(b) and int(b) % 2 == 1
                    return -math.inf if (a < 0 and odd) else math.inf
            if b < 0:
                self.fail(e, "power(...) with whole Numbers needs an exponent of 0 or more. "
                             "Use a Decimal (like 2.0) for fractions.")
            result, base = 1, a
            while b > 0:          # exponentiation by squaring, same as the C runtime
                if b & 1:
                    result = self.check_int(e, result * base)
                b >>= 1
                if b:
                    base = self.check_int(e, base * base)
            return result
        if name == "to_number":
            v = args[0]
            if isinstance(v, int):
                return v
            r = parse_whole(v)
            if r is None:
                self.fail(e, f"I can't turn {quote_text(v)} into a whole Number.")
            return r
        if name == "to_decimal":
            v = args[0]
            if isinstance(v, float):
                return v
            r = parse_decimal(v)
            if r is None:
                self.fail(e, f"I can't turn {quote_text(v)} into a Decimal.")
            return r
        if name == "to_text":
            return args[0]
        if name == "uppercase":
            return ascii_case(args[0], True)
        if name == "lowercase":
            return ascii_case(args[0], False)
        if name == "trim":
            return args[0].strip(WS)
        if name == "characters":
            return FbList(list(args[0]))
        if name == "piece":
            text, start, count = args
            if start < 1:
                self.fail(e, "Positions start at 1. Give piece a starting position of 1 or more.")
            if count < 0:
                self.fail(e, "Give piece a count of 0 or more.")
            return text[start - 1:start - 1 + count]
        if name == "find":
            return args[0].find(args[1]) + 1
        if name == "starts_with":
            return args[0].startswith(args[1])
        if name == "ends_with":
            return args[0].endswith(args[1])
        if name == "replace":
            if not args[1]:
                self.fail(e, "Give replace a non-empty text to look for.")
            return args[0].replace(args[1], args[2])
        if name == "split":
            text, sep = args
            if sep == "":
                return FbList(list(text))
            return FbList(text.split(sep))
        if name == "join":
            return args[1].join(args[0].items)
        if name in ("read_file", "read_lines"):
            text, problem = read_text_file(args[0])
            if problem:
                self.fail(e, problem)
            return text if name == "read_file" else FbList(split_lines(text))
        if name in ("write_file", "append_to_file"):
            try:
                if "\x00" in args[0]:
                    raise OSError("zero byte in file name")
                with open(args[0], "wb" if name == "write_file" else "ab") as fh:
                    fh.write(args[1].encode("utf-8", "surrogatepass"))
            except OSError:
                self.fail(e, f"I couldn't write to the file {quote_text(args[0])}.")
            return None
        if name == "file_exists":
            return os.path.isfile(args[0])
        if name == "arguments":
            return FbList(list(self.args))
        if name in ("today", "time_now"):
            fixed = fake_now()
            if fixed:
                return fixed[0] if name == "today" else fixed[1]
            return time.strftime("%Y-%m-%d" if name == "today" else "%H:%M:%S", time.localtime())
        if name == "timer":
            return float(time.perf_counter() - self.started)
        if name == "exit":
            if args[0] < 0 or args[0] > 255:
                self.fail(e, f"exit(...) needs a code from 0 to 255, not {args[0]}.")
            self.out.flush()
            raise ProgramExit(args[0])
        if name == "keys":
            return FbList(list(args[0].items.keys()))
        if name == "values":
            return FbList(list(args[0].items.values()))
        if name == "decimals":
            d, places = args
            if places < 0 or places > 20:
                self.fail(e, f"decimals(...) can show 0 to 20 decimal places, not {places}.")
            return decimals_text(d, places)
        raise AssertionError(name)


def run_program(prog: N.Program, out=None, inp=None, args=None, before_statement=None):
    """Run in a thread with a big stack so deep (but finite) recursion works."""
    interp = Interpreter(prog, out, inp, args)
    interp.before_statement = before_statement
    result = {}

    def target():
        try:
            interp.run()
        except BaseException as exc:  # pass errors back to the caller's thread
            result["error"] = exc

    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(max(old_limit, MAX_DEPTH * 12 + 1000))
    try:
        old_size = threading.stack_size()
        try:
            threading.stack_size(512 * 1024 * 1024)
        except (ValueError, RuntimeError):
            pass
        t = threading.Thread(target=target, daemon=True)
        t.start()
        while t.is_alive():
            t.join(0.2)
        try:
            threading.stack_size(old_size)
        except (ValueError, RuntimeError):
            pass
    finally:
        sys.setrecursionlimit(old_limit)
    if "error" in result:
        raise result["error"]
