"""C code generator: checked Fairbear syntax tree -> one standalone C11 file.

Memory rules (see runtime/fairbear_runtime.h):
  * every expression is lowered into a temporary, in evaluation order, so
    the C program does things in exactly the same order as the interpreter;
  * temporaries are either *owned* (released at the end of the statement)
    or *borrowed* (a view into a variable that outlives the statement);
  * variables own one reference; storing retains, leaving a scope releases;
  * `return`, `stop` and `skip` release everything they jump out of.
"""

from __future__ import annotations

import os
from typing import Dict, List, Optional, Tuple

from . import nodes as N
from .types import BOOLEAN, DECIMAL, NOTHING, NUMBER, TEXT, DictType, EnumType, ListType, StructType, Type

RUNTIME_PATH = os.path.join(os.path.dirname(__file__), "runtime", "fairbear_runtime.h")
GRAPHICS_PATH = os.path.join(os.path.dirname(__file__), "runtime", "fairbear_graphics.h")


def link_libs(c_src: str, target_windows: bool, target_mac: bool) -> List[str]:
    """System libraries a generated program needs (graphics / sound)."""
    window = "#define FB_USE_WINDOW 1" in c_src
    sound = "#define FB_USE_SOUND 1" in c_src
    libs: List[str] = []
    if target_windows:
        if "#define FB_USE_ARGS 1" in c_src:
            libs += ["-lshell32"]
        if window:
            libs += ["-luser32", "-lgdi32"]
        if window or sound:
            libs += ["-lwinmm"]
    elif not target_mac:
        if window or sound:
            libs += ["-ldl"]      # X11 and ALSA are loaded at run time with dlopen
    return libs


def mangle(name: str) -> str:
    return "".join(c if (c.isascii() and (c.isalnum() or c == "_")) else f"_u{ord(c):04x}" for c in name)


def c_string(s: str) -> str:
    out = ['"']
    for b in s.encode("utf-8"):
        ch = chr(b)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "?":
            out.append("\\?")
        elif 32 <= b < 127:
            out.append(ch)
        else:
            out.append("\\%03o" % b)
    out.append('"')
    return "".join(out)


def c_double(d: float) -> str:
    r = repr(float(d))
    if r in ("inf", "-inf", "nan"):
        return {"inf": "HUGE_VAL", "-inf": "(-HUGE_VAL)", "nan": "(0.0/0.0)"}[r]
    if "." not in r and "e" not in r and "E" not in r:
        r += ".0"
    return r


def c_int(n: int) -> str:
    if n == -(2 ** 63):
        return "INT64_MIN"
    return f"INT64_C({n})"


def is_obj(t: Optional[Type]) -> bool:
    return t is not None and t.is_object


# Storage, box and unbox operations at the boundary of the tagged runtime.
SCALARS: Dict[Type, Tuple[str, str, str]] = {NUMBER: ("int64_t", "fb_num", "FB_N"), DECIMAL: ("double", "fb_dec", "FB_D"),
           BOOLEAN: ("int", "fb_bool", "FB_B")}


def packed_numbers(body):
    """Only pack top-level empty Number lists that provably never escape.

    Reject every use except append, length and iteration, including future AST
    constructs. A second declaration is ambiguous even if in a different scope.
    """
    candidates = {s.name: s for s in body if isinstance(s, N.Let) and isinstance(s.ty, ListType)
                  and s.ty.elem is NUMBER and isinstance(s.value, N.ListLit) and not s.value.items}
    stack = [body]
    seen = set()
    while stack and candidates:
        node = stack.pop()
        if isinstance(node, (tuple, list)):
            stack.extend(node)
        elif isinstance(node, N.Node) and id(node) not in seen:
            seen.add(id(node))
            if isinstance(node, N.Let) and candidates.get(node.name) is not node:
                candidates.pop(node.name, None)
            if isinstance(node, N.Name):
                candidates.pop(node.name, None)
            for field, child in vars(node).items():
                if isinstance(child, N.Name) and ((isinstance(node, N.AddTo) and field == "target")
                        or (isinstance(node, N.ForEach) and field == "iterable")
                        or (isinstance(node, N.Length) and field == "operand")):
                    continue
                stack.append(child)
    return candidates


class Scope:
    def __init__(self, kind: str, brk: str = "", cont: str = "", rb: str = ""):
        self.kind = kind            # "func" | "block" | "loop" | "try"
        self.vars: List[str] = []   # C names that own an object reference
        self.brk = brk
        self.cont = cont
        self.rb = rb                # C variable: root-stack height when the scope began
        self.tr = ""                # "try" scopes: the FbTry record to pop on the way out


def has_try(body) -> bool:
    for s in body:
        if isinstance(s, N.Try):
            return True
        for attr in ("body", "else_body", "otherwise", "fails"):
            sub = getattr(s, attr, None)
            if isinstance(sub, list) and has_try(sub):
                return True
        for _, b in getattr(s, "branches", None) or []:
            if has_try(b):
                return True
        for _, b in getattr(s, "cases", None) or []:
            if has_try(b):
                return True
    return False


class CGen:
    def __init__(self, prog: N.Program):
        self.prog = prog
        self.lines: List[str] = []
        self.ind = 0
        self.literals: Dict[str, str] = {}
        self.counter = 0
        self.scopes: List[Scope] = []
        self.temps: Optional[List[Tuple[str, bool]]] = None
        self.in_main = False
        self.packed = {}
        self.active_packed = set()
        self.keep_all = False       # function contains `try`: every variable goes on the root stack
        self.problems: List[str] = []   # C names of `the problem`, innermost last

    # -------------------------------------------------------------- output
    def emit(self, line: str):
        self.lines.append("    " * self.ind + line)

    def fresh(self, prefix: str) -> str:
        self.counter += 1
        return f"{prefix}{self.counter}"

    def lit_text(self, s: str) -> str:
        if s not in self.literals:
            self.literals[s] = f"L{len(self.literals)}"
        return self.literals[s]

    # ---------------------------------------------------------- statements
    def begin_stmt(self, line: int):
        self.emit("{" + f" /* line {line} */")
        self.ind += 1
        self.temps = []
        return len(self.lines)

    def end_stmt(self, mark: int):
        temps = self.temps or []
        owned = [name for name, o in temps if o]
        for name in reversed(owned):
            self.emit(f"fb_release({name});")
        if owned:
            self.emit(f"fb_nroots -= {len(owned)};")
        if temps:
            decl = "    " * self.ind + "FbValue " + ", ".join(f"{n} = {{0}}" for n, _ in temps) + ";"
            if owned:   # owned temporaries are roots: a failure inside `try` releases them
                decl += " " + " ".join(f"fb_root(&{n});" for n in owned)
            self.lines.insert(mark, decl)
        self.ind -= 1
        self.emit("}")
        self.temps = None

    def release_temps_now(self):
        for name, owned in reversed(self.temps or []):
            if owned:
                self.emit(f"fb_release({name});")
                self.emit(f"{name} = fb_nothing();")

    def temp(self, owned: bool, ty: Optional[Type]) -> str:
        name = self.fresh("t")
        self.temps.append((name, owned and is_obj(ty)))
        return name

    def set_temp(self, expr: str, owned: bool, ty: Optional[Type]) -> str:
        t = self.temp(owned, ty)
        self.emit(f"{t} = {expr};")
        return t

    def scalar(self, ty):
        # setjmp requires the original address-taken, rooted representation.
        return not self.keep_all and ty in SCALARS

    def bind(self, name, ty, value):
        if self.scalar(ty):
            self.emit(f"{name} = {SCALARS[ty][2]}({value});")
        else:
            self.emit(f"fb_assign(&{name}, {value});")

    def declare_var(self, cname: str, ty: Type):
        if self.scalar(ty):
            self.emit(f"{SCALARS[ty][0]} {cname} = 0;")
            return
        self.emit(f"FbValue {cname} = {{0}};")
        if is_obj(ty) or self.keep_all:
            self.own(cname)

    def own(self, cname: str):
        """cname owns a reference until its scope ends; list it on the root stack."""
        self.scopes[-1].vars.append(cname)
        self.emit(f"fb_root(&{cname});")

    def open_scope(self, kind: str, brk: str = "", cont: str = "") -> Scope:
        sc = Scope(kind, brk, cont, self.fresh("rb"))
        self.emit(f"int64_t {sc.rb} = fb_nroots;")
        self.scopes.append(sc)
        return sc

    def release_scope(self, scope: Scope):
        for v in reversed(scope.vars):
            self.emit(f"fb_release({v});")
        if scope.rb:
            self.emit(f"fb_nroots = {scope.rb};")
        if scope.tr:
            self.emit(f"fb_try_top = {scope.tr}.prev;")

    def block(self, body: List[N.Stmt], pre=None):
        self.emit("{")
        self.ind += 1
        self.open_scope("block")
        if pre:
            pre()
        for s in body:
            self.stmt(s)
        self.release_scope(self.scopes.pop())
        self.ind -= 1
        self.emit("}")

    def stmt(self, s: N.Stmt):
        getattr(self, "s_" + type(s).__name__)(s)

    def s_Let(self, s: N.Let):
        cname = "v_" + mangle(s.name)
        self.declare_var(cname, s.ty)
        if self.packed.get(s.name) is s:
            self.active_packed.add(s.name)
            self.emit(f"{cname} = fb_numbers_new();")
            return
        mark = self.begin_stmt(s.line)
        if s.value is None:
            if not self.scalar(s.ty):
                self.emit(f"fb_set_owned(&{cname}, {self.default(s.ty)});")
        else:
            self.bind(cname, s.ty, self.expr(s.value))
        self.end_stmt(mark)

    def place(self, t: N.Expr, line: int, create: bool = False) -> str:
        """C expression of type FbValue* for a changeable place (copy-on-write).
        `create`: a missing dictionary key may be added (only when it is being set)."""
        if isinstance(t, N.Name):
            return "&v_" + mangle(t.name)
        if isinstance(t, N.Field):
            base = self.place(t.obj, line)
            p = self.fresh("p")
            self.emit(f"FbValue *{p} = fb_field_slot({base}, {t.index});")
            return p
        base = self.place(t.obj, line)
        i = self.expr(t.index)
        p = self.fresh("p")
        if isinstance(t.obj.ty, DictType):
            self.emit(f"FbValue *{p} = fb_dict_slot({base}, {i}, {1 if create else 0}, {t.line});")
            return p
        self.emit(f"FbValue *{p} = fb_list_slot({base}, FB_N({i}), {t.line});")
        return p

    def owned_value(self, e: N.Expr) -> str:
        """An owned copy of the value, held in a root temporary until it's handed over."""
        v = self.expr(e)
        o = self.temp(True, e.ty)
        self.emit(f"{o} = {v};")
        self.emit(f"fb_retain({o});")
        return o

    def s_Assign(self, s: N.Assign):
        mark = self.begin_stmt(s.line)
        target, rhs = s.target, s.value
        # `increase counts[k] by amount`: lookup before amount (which can fail),
        # copy only after arithmetic succeeds. Copy-on-write preserves entry order.
        # Never collapse calls in an index: their side effects must still occur twice.
        if (isinstance(target, N.Index) and target.ty is NUMBER and isinstance(target.obj, N.Name)
                and isinstance(target.obj.ty, DictType) and isinstance(rhs, N.Binary)
                and rhs.left is target and rhs.op in ("+", "-")
                and (isinstance(target.index, (N.Name, N.IntLit)) or
                     (isinstance(target.index, N.TextLit) and all(isinstance(p, str) for p in target.index.parts)))):
            name = self.expr(target.obj)
            key = self.expr(target.index)
            pos = self.fresh("pos")
            self.emit(f"int64_t {pos} = fb_dict_position({name}, {key}, {target.line});")
            old = self.fresh("old")
            self.emit(f"int64_t {old} = FB_N(FB_DICT({name})->vals[{pos}]);")
            amount = self.expr(rhs.right)
            op = "fb_add_i" if rhs.op == "+" else "fb_sub_i"
            self.emit(f"{old} = {op}({old}, FB_N({amount}), {rhs.line});")
            self.emit(f"fb_dict_mut(&{name})->vals[{pos}] = fb_num({old});")
            self.end_stmt(mark)
            return
        if target.ty in SCALARS:
            # Primitive slots cannot own references. Still resolve the destination
            # after evaluating the RHS, and keep all copy-on-write/bounds checks.
            value = self.expr(rhs)
            if isinstance(target, N.Name):
                self.bind("v_" + mangle(target.name), target.ty, value)
            else:
                slot = self.place(target, s.line, create=True)
                self.emit(f"*{slot} = {value};")
            self.end_stmt(mark)
            return
        if (isinstance(target, N.Name) and target.ty is TEXT and isinstance(rhs, N.Binary)
                and rhs.op == "+" and isinstance(rhs.left, N.Name) and rhs.left.name == target.name):
            suffix = self.expr(rhs.right)
            self.emit(f"fb_text_append(&v_{mangle(target.name)}, {suffix});")
            self.end_stmt(mark)
            return
        o = self.owned_value(s.value)
        p = self.place(s.target, s.line, create=True)
        self.emit(f"fb_set_owned({p}, {o});")
        self.emit(f"{o} = fb_nothing();")      # handed over
        self.end_stmt(mark)

    def is_packed(self, e):
        return (isinstance(e, N.Name) and e.name in self.active_packed
                and isinstance(e.ty, ListType) and e.ty.elem is NUMBER)

    def s_AddTo(self, s: N.AddTo):
        mark = self.begin_stmt(s.line)
        if self.is_packed(s.target):
            value = self.expr(s.value)
            self.emit(f"fb_numbers_push(&{self.expr(s.target)}, FB_N({value}));")
            self.end_stmt(mark)
            return
        o = self.owned_value(s.value)
        p = self.place(s.target, s.line)
        self.emit(f"fb_list_push_owned({p}, {o});")
        self.emit(f"{o} = fb_nothing();")      # handed over
        self.end_stmt(mark)

    def s_Remove(self, s: N.Remove):
        mark = self.begin_stmt(s.line)
        if s.index is not None:
            i = self.expr(s.index)
            p = self.place(s.target, s.line)
            self.emit(f"fb_list_remove_at({p}, FB_N({i}), {s.line});")
        else:
            o = self.owned_value(s.value)
            p = self.place(s.target, s.line)
            fn = "fb_dict_remove" if getattr(s, "dict_ty", None) is not None else "fb_list_remove_value"
            self.emit(f"{fn}({p}, {o});")
        self.end_stmt(mark)

    def s_ListOp(self, s: N.ListOp):
        mark = self.begin_stmt(s.line)
        p = self.place(s.target, s.line)
        self.emit(f"fb_list_{s.op}({p});")
        self.end_stmt(mark)

    def s_Print(self, s: N.Print):
        mark = self.begin_stmt(s.line)
        v = "fb_nothing()" if s.value is None else self.expr(s.value)
        self.emit(f"fb_print({v}, {1 if s.newline else 0});")
        self.end_stmt(mark)

    def s_ExprStmt(self, s: N.ExprStmt):
        mark = self.begin_stmt(s.line)
        self.expr(s.expr)
        self.end_stmt(mark)

    def cond_into(self, var: str, cond: N.Expr):
        mark = self.begin_stmt(cond.line)
        c = self.expr(cond)
        self.emit(f"{var} = FB_B({c});")
        self.end_stmt(mark)

    def s_If(self, s: N.If):
        c = self.fresh("c")
        self.emit("{")
        self.ind += 1
        self.emit(f"int {c} = 0;")
        self.if_chain(c, s.branches, s.else_body)
        self.ind -= 1
        self.emit("}")

    def if_chain(self, c, branches, else_body):
        cond, body = branches[0]
        self.cond_into(c, cond)
        self.emit(f"if ({c})")
        self.block(body)
        rest = branches[1:]
        if rest or else_body is not None:
            self.emit("else {")
            self.ind += 1
            if rest:
                self.if_chain(c, rest, else_body)
            else:
                for st in []:
                    pass
                self.block(else_body)
            self.ind -= 1
            self.emit("}")

    def counter_type(self) -> str:
        # loop counters live across setjmp in functions with `try`: keep them out of registers
        return "volatile int64_t" if self.keep_all else "int64_t"

    def loop_scope(self) -> Scope:
        return self.open_scope("loop", self.fresh("brk"), self.fresh("cont"))

    def loop_body(self, sc: Scope, body, pre=None):
        self.emit("{")
        self.ind += 1
        if pre:
            pre()
        self.block(body)
        self.emit(f"{sc.cont}: ;")
        self.ind -= 1

    def end_loop(self, sc: Scope):
        self.emit("}")
        self.emit(f"{sc.brk}: ;")
        self.scopes.pop()
        self.release_scope(sc)
        self.ind -= 1
        self.emit("}")

    def s_While(self, s: N.While):
        self.emit("{")
        self.ind += 1
        sc = self.loop_scope()
        c = self.fresh("c")
        self.emit(f"int {c} = 0;")
        self.emit("for (;;)")
        self.loop_body(sc, s.body, pre=lambda: (self.cond_into(c, s.cond), self.emit(f"if (!{c}) break;")))
        self.end_loop(sc)

    def s_Repeat(self, s: N.Repeat):
        self.emit("{")
        self.ind += 1
        sc = self.loop_scope()
        if s.count is None:
            self.emit("for (;;)")
        else:
            n, i = self.fresh("n"), self.fresh("i")
            self.emit(f"{self.counter_type()} {n} = 0, {i};")
            mark = self.begin_stmt(s.line)
            v = self.expr(s.count)
            self.emit(f"{n} = FB_N({v});")
            self.end_stmt(mark)
            self.emit(f"for ({i} = 0; {i} < {n}; {i}++)")
        self.loop_body(sc, s.body)
        self.end_loop(sc)

    def s_ForRange(self, s: N.ForRange):
        self.emit("{")
        self.ind += 1
        sc = self.loop_scope()
        a, b, i = self.fresh("a"), self.fresh("b"), self.fresh("i")
        var = "v_" + mangle(s.var)
        self.emit(f"{self.counter_type()} {a} = 0, {b} = 0, {i};")
        self.declare_var(var, NUMBER)
        mark = self.begin_stmt(s.line)
        va = self.expr(s.start)
        self.emit(f"{a} = FB_N({va});")
        vb = self.expr(s.end)
        self.emit(f"{b} = FB_N({vb});")
        self.end_stmt(mark)
        cmp = ">=" if s.down else "<="
        step = f"{i}--" if s.down else f"{i}++"
        self.emit(f"if ({a} {cmp} {b})")
        self.emit(f"for ({i} = {a};; {step})")
        self.loop_body(sc, s.body, pre=lambda: self.bind(var, NUMBER, f"fb_num({i})"))
        self.emit(f"    if ({i} == {b}) break;")
        self.end_loop(sc)

    def s_ForEach(self, s: N.ForEach):
        self.emit("{")
        self.ind += 1
        sc = self.loop_scope()
        it, i = self.fresh("it"), self.fresh("i")
        var = "v_" + mangle(s.var)
        packed = self.is_packed(s.iterable)
        self.emit(f"{self.counter_type()} {i};")
        if not packed:
            self.emit(f"FbValue {it} = {{0}};")
            self.own(it)
        self.declare_var(var, s.elem_ty)
        if s.position:
            pos = "v_" + mangle(s.position)
            self.declare_var(pos, NUMBER)
        if packed:
            # Appends may realloc, but cannot change earlier items. Capture
            # only the original length and reload the buffer on every pass.
            v = self.expr(s.iterable)
            limit = self.fresh("length")
            self.emit(f"int64_t {limit} = FB_NUMBERS({v})->len;")
            item = f"fb_num(FB_NUMBERS({v})->items[{i}])"
        else:
            limit = f"FB_LIST({it})->len"
            item = f"FB_LIST({it})->items[{i}]"
            mark = self.begin_stmt(s.line)
            v = self.expr(s.iterable)
            if s.iterable.ty is TEXT:
                self.emit(f"{it} = fb_text_chars({v});")
            elif isinstance(s.iterable.ty, DictType):
                self.emit(f"{it} = fb_dict_list({v}, 0);")
            else:
                self.emit(f"fb_assign(&{it}, {v});")
            self.end_stmt(mark)
        self.emit(f"for ({i} = 0; {i} < {limit}; {i}++)")

        def bind_item():
            self.bind(var, s.elem_ty, item)
            if s.position:
                self.bind(pos, NUMBER, f"fb_num({i} + 1)")

        self.loop_body(sc, s.body, pre=bind_item)
        self.end_loop(sc)

    def s_Match(self, s: N.Match):
        self.emit("{")
        self.ind += 1
        sc = self.open_scope("block")
        m = self.fresh("m")
        self.emit(f"FbValue {m} = {{0}};")
        self.own(m)
        mark = self.begin_stmt(s.line)
        v = self.expr(s.subject)
        self.emit(f"fb_assign(&{m}, {v});")
        self.end_stmt(mark)
        if isinstance(s.subject_ty, EnumType):
            self.emit(f"switch (fb_tag({m})) {{")
            for pat, body in s.cases:
                self.emit(f"case {pat.tag}:")

                def binds(pat=pat):
                    for k, (b, bt) in enumerate(zip(pat.binds, pat.bind_types)):
                        cname = "v_" + mangle(b)
                        self.declare_var(cname, bt)
                        self.bind(cname, bt, f"fb_field({m}, {k})")
                self.block(body, pre=binds)
                self.emit("    break;")
            if s.otherwise is not None:
                self.emit("default:")
                self.block(s.otherwise)
                self.emit("    break;")
            self.emit("}")
        else:
            first = True
            for pat, body in s.cases:
                lit = self.const(pat.literal)
                self.emit(f"{'if' if first else 'else if'} (fb_equal({m}, {lit}))")
                self.block(body)
                first = False
            if s.otherwise is not None:
                if first:
                    self.block(s.otherwise)
                else:
                    self.emit("else")
                    self.block(s.otherwise)
        self.scopes.pop()
        self.release_scope(sc)
        self.ind -= 1
        self.emit("}")

    def const(self, e: N.Expr) -> str:
        if isinstance(e, N.Convert):
            return f"fb_dec({c_double(float(e.operand.value))})"
        if isinstance(e, N.IntLit):
            return f"fb_num({c_int(e.value)})"
        if isinstance(e, N.DecLit):
            return f"fb_dec({c_double(e.value)})"
        if isinstance(e, N.BoolLit):
            return f"fb_bool({1 if e.value else 0})"
        if isinstance(e, N.TextLit):
            return self.lit_text("".join(p for p in e.parts if isinstance(p, str)))
        raise AssertionError(e)

    def release_until(self, kind_stop) -> None:
        for sc in reversed(self.scopes):
            if kind_stop(sc):
                return
            self.release_scope(sc)

    def innermost_loop(self) -> Scope:
        for sc in reversed(self.scopes):
            if sc.kind == "loop":
                return sc
        raise AssertionError("stop outside loop")

    def s_Try(self, s: N.Try):
        tr = self.fresh("tr")
        self.emit("{")
        self.ind += 1
        self.emit(f"FbTry {tr};")
        self.emit(f"fb_try_push(&{tr});")
        self.emit(f"if (FB_SETJMP({tr}.env) == 0) {{")
        self.ind += 1
        sc = self.open_scope("try")
        sc.tr = tr
        for st in s.body:
            self.stmt(st)
        self.scopes.pop()
        self.release_scope(sc)            # also pops the try record
        self.ind -= 1
        self.emit("} else {")             # the runtime already released the abandoned work
        self.ind += 1
        fs = self.open_scope("block")
        pv = self.fresh("pr")
        self.emit(f"FbValue {pv} = fb_take_problem();")
        self.own(pv)
        self.problems.append(pv)
        for st in s.fails:
            self.stmt(st)
        self.problems.pop()
        self.scopes.pop()
        self.release_scope(fs)
        self.ind -= 1
        self.emit("}")
        self.ind -= 1
        self.emit("}")

    def s_Expect(self, s: N.Expect):
        mark = self.begin_stmt(s.line)
        cond = s.cond
        if isinstance(cond, N.Binary) and cond.op == "==":
            # Keep both values for the diagnostic; never re-run a caller's expression.
            actual = self.expr(cond.left)
            expected = self.expr(cond.right)
            self.emit(f"if (!fb_equal({actual}, {expected})) {{")
            self.ind += 1
            self.emit("FbBuf msg = {0, 0, 0};")
            self.emit('fb_buf_puts(&msg, "Expected: ");')
            self.emit(f"fb_fmt(&msg, {expected}, 1);")
            self.emit('fb_buf_puts(&msg, "; actual: ");')
            self.emit(f"fb_fmt(&msg, {actual}, 1);")
            self.emit(f"fb_raise_n({s.line}, msg.p, msg.len);")
            self.ind -= 1
            self.emit("}")
        else:
            value = self.expr(cond)
            self.emit(f'if (!FB_B({value})) fb_fail({s.line}, "Expected: true; actual: false");')
        self.end_stmt(mark)

    def s_Fail(self, s: N.Fail):
        mark = self.begin_stmt(s.line)
        v = self.expr(s.value)
        self.emit(f"fb_fail_text({v}, {s.line});")
        self.end_stmt(mark)

    def e_Problem(self, e: N.Problem):
        return self.problems[-1]

    def s_Stop(self, s):
        loop = self.innermost_loop()
        self.release_until(lambda sc: sc is loop)
        self.emit(f"goto {loop.brk};")

    def s_Skip(self, s):
        loop = self.innermost_loop()
        self.release_until(lambda sc: sc is loop)
        self.emit(f"goto {loop.cont};")

    def s_Return(self, s: N.Return):
        mark = self.begin_stmt(s.line)
        if s.value is not None:
            v = self.expr(s.value)
            self.emit(f"FbValue r_ = {v};")
            self.emit("fb_retain(r_);")
            self.release_temps_now()
            self.release_until(lambda sc: False)
            self.emit("fb_depth--;")
            self.emit("return r_;")
        else:
            self.release_until(lambda sc: False)
            if self.in_main:
                self.emit("return;")
            else:
                self.emit("fb_depth--;")
                self.emit("return fb_nothing();")
        self.end_stmt(mark)

    # -------------------------------------------------------- defaults
    def default(self, t: Type) -> str:
        if t is NUMBER:
            return "fb_num(0)"
        if t is DECIMAL:
            return "fb_dec(0.0)"
        if t is BOOLEAN:
            return "fb_bool(0)"
        if t is TEXT:
            return self.lit_text("")
        if isinstance(t, ListType):
            return "fb_list_new(0)"
        if isinstance(t, DictType):
            return "fb_dict_new(0)"
        if isinstance(t, (StructType, EnumType)):
            return f"D_{mangle(t.name)}()"
        return "fb_nothing()"

    # ------------------------------------------------------- expressions
    def expr(self, e: N.Expr) -> str:
        return getattr(self, "e_" + type(e).__name__)(e)

    def e_IntLit(self, e):
        return f"fb_num({c_int(e.value)})"

    def e_DecLit(self, e):
        return f"fb_dec({c_double(e.value)})"

    def e_BoolLit(self, e):
        return f"fb_bool({1 if e.value else 0})"

    def e_TextLit(self, e: N.TextLit):
        parts = [self.lit_text(p) if isinstance(p, str) else self.expr(p) for p in e.parts if p != ""]
        if not parts:
            return self.lit_text("")
        acc = parts[0]
        for p in parts[1:]:
            acc = self.set_temp(f"fb_concat({acc}, {p})", True, TEXT)
        return acc

    def e_ListLit(self, e: N.ListLit):
        t = self.set_temp(f"fb_list_new({len(e.items)})", True, e.ty)
        for it in e.items:
            v = self.expr(it)
            self.emit(f"fb_list_push(&{t}, {v});")
        return t

    def e_DictLit(self, e: N.DictLit):
        t = self.set_temp(f"fb_dict_new({len(e.keys)})", True, e.ty)
        for k, v in zip(e.keys, e.values):
            kv = self.expr(k)
            vv = self.expr(v)
            self.emit(f"fb_dict_put(&{t}, {kv}, {vv});")
        return t

    def e_Name(self, e: N.Name):
        if e.kind == "var":
            name = "v_" + mangle(e.name)
            return f"{SCALARS[e.ty][1]}({name})" if e.ty is not None and self.scalar(e.ty) else name
        return self.set_temp(f"fb_variant_new(&T_{mangle(e.enum_type.name)}, {e.tag}, 0)", True, e.ty)

    def e_Convert(self, e: N.Convert):
        v = self.expr(e.operand)
        if e.to == "decimal":
            return self.set_temp(f"fb_dec((double)FB_N({v}))", False, DECIMAL)
        return self.set_temp(f"fb_to_text({v})", True, TEXT)

    def e_Field(self, e: N.Field):
        if e.kind == "variant":
            return self.set_temp(f"fb_variant_new(&T_{mangle(e.enum_type.name)}, {e.tag}, 0)", True, e.ty)
        v = self.expr(e.obj)
        return self.set_temp(f"fb_field({v}, {e.index})", False, e.ty)

    def e_Index(self, e: N.Index):
        v = self.expr(e.obj)
        i = self.expr(e.index)
        if e.obj.ty is TEXT:
            return self.set_temp(f"fb_text_at({v}, FB_N({i}), {e.line})", True, TEXT)
        if isinstance(e.obj.ty, DictType):
            return self.set_temp(f"fb_dict_get({v}, {i}, {e.line})", False, e.ty)
        return self.set_temp(f"fb_list_get({v}, FB_N({i}), {e.line})", False, e.ty)

    def e_Length(self, e: N.Length):
        v = self.expr(e.operand)
        if self.is_packed(e.operand):
            return self.set_temp(f"fb_num(FB_NUMBERS({v})->len)", False, NUMBER)
        return self.set_temp(f"fb_num(fb_length({v}))", False, NUMBER)

    def e_Ask(self, e: N.Ask):
        p = "fb_nothing()" if e.prompt is None else self.expr(e.prompt)
        kind = {"text": 0, "number": 1, "decimal": 2}[e.kind]
        return self.set_temp(f"fb_ask({p}, {kind}, {e.line})", True, e.ty)

    def e_Random(self, e: N.Random):
        lo = self.expr(e.low)
        hi = self.expr(e.high)
        return self.set_temp(f"fb_num(fb_random(FB_N({lo}), FB_N({hi}), {e.line}))", False, NUMBER)

    def e_Unary(self, e: N.Unary):
        v = self.expr(e.operand)
        if e.op == "not":
            return self.set_temp(f"fb_bool(!FB_B({v}))", False, BOOLEAN)
        if e.ty is DECIMAL:
            return self.set_temp(f"fb_dec(-FB_D({v}))", False, DECIMAL)
        return self.set_temp(f"fb_num(fb_neg_i(FB_N({v}), {e.line}))", False, NUMBER)

    def e_Binary(self, e: N.Binary):
        op = e.op
        if op in ("and", "or"):
            t = self.temp(False, BOOLEAN)
            a = self.expr(e.left)
            self.emit(f"{t} = {a};")
            self.emit(f"if ({'' if op == 'and' else '!'}FB_B({t})) {{")
            self.ind += 1
            b = self.expr(e.right)
            self.emit(f"{t} = {b};")
            self.ind -= 1
            self.emit("}")
            return t
        a = self.expr(e.left)
        b = self.expr(e.right)
        lt = e.left.ty
        line = e.line
        if op == "+":
            kind = getattr(e, "kind", "number")
            if kind == "text":
                return self.set_temp(f"fb_concat({a}, {b})", True, TEXT)
            if kind == "list":
                return self.set_temp(f"fb_list_concat({a}, {b})", True, e.ty)
            if kind == "decimal":
                return self.set_temp(f"fb_dec(FB_D({a}) + FB_D({b}))", False, DECIMAL)
            return self.set_temp(f"fb_num(fb_add_i(FB_N({a}), FB_N({b}), {line}))", False, NUMBER)
        if op in ("-", "*"):
            if lt is DECIMAL:
                return self.set_temp(f"fb_dec(FB_D({a}) {op} FB_D({b}))", False, DECIMAL)
            fn = "fb_sub_i" if op == "-" else "fb_mul_i"
            return self.set_temp(f"fb_num({fn}(FB_N({a}), FB_N({b}), {line}))", False, NUMBER)
        if op == "/":
            return self.set_temp(f"fb_dec(fb_div_d(FB_D({a}), FB_D({b}), {line}))", False, DECIMAL)
        if op == "mod":
            return self.set_temp(f"fb_num(fb_mod_i(FB_N({a}), FB_N({b}), {line}))", False, NUMBER)
        if op in ("==", "!="):
            neg = "!" if op == "!=" else ""
            if lt is NUMBER:
                return self.set_temp(f"fb_bool(FB_N({a}) {op} FB_N({b}))", False, BOOLEAN)
            if lt is DECIMAL:
                return self.set_temp(f"fb_bool(FB_D({a}) {op} FB_D({b}))", False, BOOLEAN)
            return self.set_temp(f"fb_bool({neg}fb_equal({a}, {b}))", False, BOOLEAN)
        if op in ("<", ">", "<=", ">="):
            if lt is NUMBER:
                return self.set_temp(f"fb_bool(FB_N({a}) {op} FB_N({b}))", False, BOOLEAN)
            if lt is DECIMAL:
                return self.set_temp(f"fb_bool(FB_D({a}) {op} FB_D({b}))", False, BOOLEAN)
            return self.set_temp(f"fb_bool(fb_text_cmp({a}, {b}) {op} 0)", False, BOOLEAN)
        if op == "contains":
            return self.set_temp(f"fb_bool(fb_contains({a}, {b}))", False, BOOLEAN)
        if op == "has":
            return self.set_temp(f"fb_bool(fb_dict_has({a}, {b}))", False, BOOLEAN)
        raise AssertionError(op)

    def e_Call(self, e: N.Call):
        args = [self.expr(a) for a in e.args]
        if e.kind == "func":
            return self.set_temp(f"f_{mangle(e.callee.name)}({', '.join(args)})", True, e.ty)
        if e.kind == "struct":
            st = e.struct_type
            if not args:
                return self.set_temp(self.default(st), True, st)
            t = self.set_temp(f"fb_struct_new(&T_{mangle(st.name)}, {len(st.fields)})", True, st)
            for k, src in enumerate(e.field_sources):
                ft = st.field_types[k]
                if src is not None:
                    self.emit(f"fb_init_field({t}, {k}, {args[src]});")
                elif ft is TEXT:
                    self.emit(f"fb_init_field({t}, {k}, {self.default(ft)});")
                else:
                    self.emit(f"FB_REC({t})->f[{k}] = {self.default(ft)};")
            return t
        if e.kind == "variant":
            et = e.enum_type
            t = self.set_temp(f"fb_variant_new(&T_{mangle(et.name)}, {e.tag}, {len(args)})", True, et)
            for k, a in enumerate(args):
                self.emit(f"fb_init_field({t}, {k}, {a});")
            return t
        return self.builtin(e, e.builtin, args)

    def gfx_builtin(self, e: N.Call, name: str, args: List[str]) -> str:
        from .checker import GFX_BUILTINS
        kinds = GFX_BUILTINS[name][0]
        line = e.line
        cargs = []
        for a, k in zip(args, kinds):
            cargs.append(f"FB_D({a})" if k == "n" else f"FB_N({a})" if k == "N" else a)
        call = f"fb_{name}({', '.join(cargs + [str(line)])})"
        if name in ("rgb",):
            return self.set_temp(f"fb_rgb({', '.join(cargs)})", True, TEXT)
        if name == "distance":
            return self.set_temp(f"fb_dec(fb_distance({', '.join(cargs)}))", False, DECIMAL)
        if name in ("key_down", "key_pressed", "mouse_down", "mouse_clicked"):
            return self.set_temp(f"fb_bool({call})", False, BOOLEAN)
        if name in ("mouse_x", "mouse_y"):
            return self.set_temp(f"fb_num({call})", False, NUMBER)
        self.emit(f"{call};")
        return "fb_nothing()"

    def builtin(self, e: N.Call, name: str, args: List[str]) -> str:
        from .checker import GFX_BUILTINS
        if name in GFX_BUILTINS:
            return self.gfx_builtin(e, name, args)
        line = e.line
        t0 = e.args[0].ty if e.args else None
        if name in ("round", "floor", "ceiling"):
            how = {"floor": 0, "ceiling": 1, "round": 2}[name]
            return self.set_temp(f"fb_num(fb_to_whole(FB_D({args[0]}), {how}, {line}))", False, NUMBER)
        if name == "abs":
            if t0 is DECIMAL:
                return self.set_temp(f"fb_dec(fabs(FB_D({args[0]})))", False, DECIMAL)
            return self.set_temp(f"fb_num(fb_abs_i(FB_N({args[0]}), {line}))", False, NUMBER)
        if name == "sqrt":
            return self.set_temp(f"fb_dec(fb_sqrt(FB_D({args[0]}), {line}))", False, DECIMAL)
        if name in ("min", "max"):
            cmp = "<=" if name == "min" else ">="
            acc = "FB_N" if e.ty is NUMBER else "FB_D"
            a, b = args
            return self.set_temp(f"({acc}({a}) {cmp} {acc}({b}) ? {a} : {b})", False, e.ty)
        if name == "power":
            if e.ty is NUMBER:
                return self.set_temp(f"fb_num(fb_power_i(FB_N({args[0]}), FB_N({args[1]}), {line}))", False, NUMBER)
            return self.set_temp(f"fb_dec(pow(FB_D({args[0]}), FB_D({args[1]})))", False, DECIMAL)
        if name == "to_number":
            if t0 is NUMBER:
                return args[0]
            return self.set_temp(f"fb_num(fb_to_number({args[0]}, {line}))", False, NUMBER)
        if name == "to_decimal":
            if t0 is DECIMAL:
                return args[0]
            return self.set_temp(f"fb_dec(fb_to_decimal({args[0]}, {line}))", False, DECIMAL)
        if name == "to_text":
            return args[0]
        if name in ("uppercase", "lowercase"):
            return self.set_temp(f"fb_case({args[0]}, {1 if name == 'uppercase' else 0})", True, TEXT)
        if name == "trim":
            return self.set_temp(f"fb_trim({args[0]})", True, TEXT)
        if name == "characters":
            return self.set_temp(f"fb_text_chars({args[0]})", True, e.ty)
        if name == "piece":
            return self.set_temp(f"fb_piece({args[0]}, FB_N({args[1]}), FB_N({args[2]}), {line})", True, TEXT)
        if name == "find":
            return self.set_temp(f"fb_num(fb_find({args[0]}, {args[1]}))", False, NUMBER)
        if name in ("starts_with", "ends_with"):
            return self.set_temp(f"fb_bool(fb_edge({args[0]}, {args[1]}, {int(name == 'ends_with')}))", False, BOOLEAN)
        if name == "replace":
            return self.set_temp(f"fb_replace({args[0]}, {args[1]}, {args[2]}, {line})", True, TEXT)
        if name == "split":
            return self.set_temp(f"fb_split({args[0]}, {args[1]})", True, e.ty)
        if name == "decimals":
            return self.set_temp(f"fb_decimals(FB_D({args[0]}), FB_N({args[1]}), {line})", True, TEXT)
        if name == "join":
            return self.set_temp(f"fb_join({args[0]}, {args[1]})", True, TEXT)
        if name in ("keys", "values"):
            return self.set_temp(f"fb_dict_list({args[0]}, {1 if name == 'values' else 0})", True, e.ty)
        if name == "read_file":
            return self.set_temp(f"fb_read_file({args[0]}, {line})", True, TEXT)
        if name == "read_lines":
            return self.set_temp(f"fb_read_lines({args[0]}, {line})", True, e.ty)
        if name in ("write_file", "append_to_file"):
            self.emit(f"fb_write_file({args[0]}, {args[1]}, {1 if name == 'append_to_file' else 0}, {line});")
            return "fb_nothing()"
        if name == "file_exists":
            return self.set_temp(f"fb_bool(fb_file_exists({args[0]}))", False, BOOLEAN)
        if name == "arguments":
            return self.set_temp("fb_arguments()", True, e.ty)
        if name in ("today", "time_now"):
            return self.set_temp(f"fb_clock_text({1 if name == 'today' else 0})", True, TEXT)
        if name == "timer":
            return self.set_temp("fb_dec(fb_timer())", False, DECIMAL)
        if name == "exit":
            self.emit(f"fb_exit(FB_N({args[0]}), {line});")
            return "fb_nothing()"
        raise AssertionError(name)

    # ---------------------------------------------------------- program
    def function(self, f: N.FuncDef):
        sig = self.prog.func_sigs[f.name]
        self.keep_all = has_try(f.body)
        self.active_packed.clear()
        self.packed = packed_numbers(f.body)
        params = ", ".join(f"FbValue {'arg' if self.scalar(pt) else 'v'}_{mangle(p.name)}"
                           for p, pt in zip(f.params, sig.params)) or "void"
        self.emit(f"static FbValue f_{mangle(f.name)}({params}) {{")
        self.ind += 1
        self.emit(f"fb_enter({c_string(f.name)}, {f.line});")
        self.scopes = []
        sc = self.open_scope("func")
        self.in_main = False
        for p, pt in zip(f.params, sig.params):
            cname = f"v_{mangle(p.name)}"
            if self.scalar(pt):
                self.declare_var(cname, pt)
                self.bind(cname, pt, "arg_" + mangle(p.name))
            if is_obj(pt):
                self.emit(f"fb_retain({cname});")
            if is_obj(pt) or self.keep_all:
                self.own(cname)
        for s in f.body:
            self.stmt(s)
        self.release_scope(sc)
        self.emit("fb_depth--;")
        self.emit("return fb_nothing();")
        self.ind -= 1
        self.emit("}")
        self.emit("")

    def main(self):
        self.emit("static void fb_program(void) {")
        self.ind += 1
        self.scopes = []
        self.keep_all = has_try(self.prog.main)
        self.active_packed.clear()
        self.packed = packed_numbers(self.prog.main)
        sc = self.open_scope("func")
        self.in_main = True
        for s in self.prog.main:
            self.stmt(s)
        self.release_scope(sc)
        self.ind -= 1
        self.emit("}")
        self.emit("")

    def type_infos(self) -> List[str]:
        out = []
        for st in self.prog.struct_types:
            m = mangle(st.name)
            names = ", ".join(c_string(f) for f in st.fields)
            out.append(f"static const char *const TN_{m}[] = {{{names}}};")
            out.append(f"static const FbType T_{m} = {{{c_string(st.name)}, 0, {len(st.fields)}, TN_{m}, NULL}};")
        for et in self.prog.enum_types:
            m = mangle(et.name)
            names = ", ".join(c_string(v) for v in et.variants)
            arity = ", ".join(str(len(p)) for p in et.payloads)
            out.append(f"static const char *const TN_{m}[] = {{{names}}};")
            out.append(f"static const int TA_{m}[] = {{{arity}}};")
            out.append(f"static const FbType T_{m} = {{{c_string(et.name)}, 1, {len(et.variants)}, TN_{m}, TA_{m}}};")
        return out

    def default_makers(self):
        types = list(self.prog.struct_types) + list(self.prog.enum_types)
        for t in types:
            self.emit(f"static FbValue D_{mangle(t.name)}(void);")
        for t in types:
            m = mangle(t.name)
            self.emit(f"static FbValue D_{m}(void) {{")
            self.ind += 1
            if isinstance(t, StructType):
                fts = t.field_types
                self.emit(f"FbValue r = fb_struct_new(&T_{m}, {len(fts)});")
            else:
                fts = t.payloads[0] if t.payloads else []
                self.emit(f"FbValue r = fb_variant_new(&T_{m}, 0, {len(fts)});")
            for k, ft in enumerate(fts):
                d = self.default(ft)
                if ft is TEXT:
                    self.emit(f"fb_init_field(r, {k}, {d});")
                else:
                    self.emit(f"FB_REC(r)->f[{k}] = {d};")
            self.emit("return r;")
            self.ind -= 1
            self.emit("}")

    def generate(self, source_name: str = "program.farrin") -> str:
        body_lines = []
        self.lines = body_lines
        self.default_makers()
        self.emit("")
        for f in self.prog.functions:
            params = ", ".join("FbValue" for _ in f.params) or "void"
            self.emit(f"static FbValue f_{mangle(f.name)}({params});")
        self.emit("")
        for f in self.prog.functions:
            self.function(f)
        self.main()
        with open(RUNTIME_PATH, "r", encoding="utf-8") as fh:
            runtime = fh.read()
        uses_gfx = getattr(self.prog, "uses_gfx", False)
        if uses_gfx:
            from .graphics import FONT
            with open(GRAPHICS_PATH, "r", encoding="utf-8") as fh:
                gfx = fh.read().replace("@FONT@", FONT.hex())
            flags = (f"#define FB_USE_WINDOW {1 if getattr(self.prog, 'uses_window', False) else 0}\n"
                     f"#define FB_USE_SOUND {1 if getattr(self.prog, 'uses_sound', False) else 0}\n")
            runtime = runtime + "\n" + flags + gfx
        if getattr(self.prog, "uses_args", False):
            runtime = "#define FB_USE_ARGS 1\n" + runtime
        # the file name goes into a C comment: never let it end the comment early
        shown = "".join(ch if ch.isprintable() else "?" for ch in os.path.basename(source_name))
        shown = shown.replace("*/", "*_/").replace("/*", "/_*")
        head = [f"/* Generated by the Fairbear compiler from {shown}.",
                " * Standalone C11: compile with  cc -std=c11 -O2 this.c -lm -pthread */",
                "", runtime, "", "/* ---------------- program ---------------- */"]
        head.extend(self.type_infos())
        names = getattr(self.prog, "file_names", None) or [source_name]
        head.append("static const char *const FB_FILES[] = {" + ", ".join(c_string(n) for n in names) + "};")
        for text, name in self.literals.items():
            head.append(f"static FbValue {name};")
        head.append("static void fb_init_literals(void) {")
        for text, name in self.literals.items():
            head.append(f"    {name} = fb_text_lit({c_string(text)}, {len(text.encode('utf-8'))});")
        head.append("}")
        head.append("static void fb_free_literals(void) {")
        for text, name in self.literals.items():
            head.append(f"    free({name}.u.o);")
        head.append("}")
        tail = ["int main(int argc, char **argv) {",
                "    fb_file_names = FB_FILES;",
                f"    fb_file_count = {len(getattr(self.prog, 'file_names', None) or [source_name])};",
                "    fb_init();",
                "    fb_init_literals();",
                "    fb_set_args(argc, argv);",
                "    fb_run_program();",
                "    fb_gfx_finish();" if uses_gfx else "",
                "    fb_finish();",
                "    fb_free_literals();",
                "    return 0;",
                "}", ""]
        return "\n".join(head + body_lines + tail)


def generate_c(prog: N.Program, source_name: str = "program.farrin") -> str:
    return CGen(prog).generate(source_name)
