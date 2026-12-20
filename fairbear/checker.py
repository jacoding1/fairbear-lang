"""The Fairbear type checker.

Walks the syntax tree, works out the type of every expression, resolves
names (variables, functions, structures, enum variants, built-ins) and
collects every problem it finds, each with a beginner-friendly hint.
It also inserts Convert nodes where Fairbear quietly helps the learner:
  * a Number used where a Decimal is expected becomes a Decimal,
  * anything joined to Text with + becomes Text.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from . import nodes as N
from .diagnostics import FairbearError, FairbearErrors, did_you_mean
from .types import (BOOLEAN, DECIMAL, NOTHING, NUMBER, PRIMS, TEXT, UNKNOWN, EnumType,
                    DictType, Hole, ListType, StructType, Type, deref, same, settle, unresolved)

BUILTINS = {
    "round": "round(x) rounds a Decimal to the nearest whole Number",
    "floor": "floor(x) rounds a Decimal down to a whole Number",
    "ceiling": "ceiling(x) rounds a Decimal up to a whole Number",
    "abs": "abs(x) gives the size of a number without its sign",
    "sqrt": "sqrt(x) gives the square root as a Decimal",
    "min": "min(a, b) gives the smaller of two numbers",
    "max": "max(a, b) gives the bigger of two numbers",
    "power": "power(base, exponent) multiplies base by itself exponent times",
    "to_number": "to_number(text) turns text like \"42\" into the Number 42",
    "to_decimal": "to_decimal(x) turns text or a Number into a Decimal",
    "to_text": "to_text(x) turns any value into Text",
    "uppercase": "uppercase(text) makes every letter a capital",
    "lowercase": "lowercase(text) makes every letter small",
    "trim": "trim(text) removes spaces from both ends",
    "find": "find(text, part) gives the first position or 0 if missing",
    "replace": "replace(text, old, new) changes every match",
    "starts_with": "starts_with(text, part) gives true or false",
    "ends_with": "ends_with(text, part) gives true or false",
    "piece": "piece(text, start, count) takes up to count characters starting at position start",
    "characters": "characters(text) gives a list of individual characters",
    "split": "split(text, separator) cuts text into a list of Text",
    "join": "join(list, separator) glues a list of Text together",
    "decimals": "decimals(x, places) shows a number with exactly that many decimal places: decimals(3.5, 2) is \"3.50\"",
    "read_file": "read_file(\"notes.txt\") gives everything in a file, as Text",
    "read_lines": "read_lines(\"notes.txt\") gives a list of the file's lines",
    "write_file": "write_file(\"notes.txt\", text) replaces what's in the file with the text",
    "append_to_file": "append_to_file(\"log.txt\", text) adds the text to the end of the file",
    "file_exists": "file_exists(\"save.txt\") is true when the file is there",
    "arguments": "arguments() gives a list of the words typed after the program's name",
    "today": "today() gives the date, like \"2026-12-19\"",
    "time_now": "time_now() gives the time of day, like \"14:05:09\"",
    "timer": "timer() gives the seconds since the program started, as a Decimal",
    "exit": "exit(code) ends the program right away; 0 means everything went well",
    "keys": "keys(dictionary) gives a list of its keys, in the order they were added",
    "values": "values(dictionary) gives a list of its values, in the order they were added",
}

TYPE_HINTS = {
    "string": "Text", "str": "Text", "int": "Number", "integer": "Number",
    "float": "Decimal", "double": "Decimal", "bool": "Boolean", "boolean": "Boolean",
    "number": "Number", "decimal": "Decimal", "text": "Text",
}

# Text, files and the system: argument kinds (T = Text, a = anything, shown as Text, N = whole Number)
SYS_BUILTINS = {
    "characters": (["T"], "list of Text"),
    "piece": (["T", "N", "N"], "Text"),
    "ends_with": (["T", "T"], "Boolean"),
    "starts_with": (["T", "T"], "Boolean"),
    "replace": (["T", "T", "T"], "Text"),
    "find": (["T", "T"], "Number"),
    "read_file": (["T"], "Text"), "read_lines": (["T"], "list of Text"),
    "write_file": (["T", "a"], "Nothing"), "append_to_file": (["T", "a"], "Nothing"),
    "file_exists": (["T"], "Boolean"), "arguments": ([], "list of Text"),
    "today": ([], "Text"), "time_now": ([], "Text"), "timer": ([], "Decimal"), "exit": (["N"], "Nothing"),
}

# Graphics & sound built-ins: argument kinds and result type.
#   n = any number (becomes a Decimal), N = whole Number, a = anything (shown as Text),
#   color / key / note = Text that must name one (checked here when written literally)
GFX_BUILTINS = {
    "window": (["n", "n", "a"], "Nothing", "window(width, height, title) opens a window of that size"),
    "background": (["color"], "Nothing", "background(color) fills the whole window with one color"),
    "circle": (["n", "n", "n", "color"], "Nothing", "circle(x, y, radius, color) draws a filled circle"),
    "rectangle": (["n", "n", "n", "n", "color"], "Nothing",
                  "rectangle(x, y, width, height, color) draws a filled rectangle; x, y is its top-left corner"),
    "line": (["n", "n", "n", "n", "color"], "Nothing", "line(x1, y1, x2, y2, color) draws a line"),
    "triangle": (["n", "n", "n", "n", "n", "n", "color"], "Nothing",
                 "triangle(x1, y1, x2, y2, x3, y3, color) draws a filled triangle"),
    "write": (["a", "n", "n", "n", "color"], "Nothing",
              "write(text, x, y, size, color) shows text in the window"),
    "next_frame": ([], "Nothing", "next_frame() shows what you drew and waits for the next frame (60 per second)"),
    "key_down": (["key"], "Boolean", "key_down(\"left\") is true while that key is held down"),
    "key_pressed": (["key"], "Boolean", "key_pressed(\"space\") is true only in the frame the key went down"),
    "mouse_x": ([], "Number", "mouse_x() is how far the mouse is from the left edge"),
    "mouse_y": ([], "Number", "mouse_y() is how far the mouse is from the top edge"),
    "mouse_down": ([], "Boolean", "mouse_down() is true while the mouse button is held"),
    "mouse_clicked": ([], "Boolean", "mouse_clicked() is true only in the frame the button went down"),
    "beep": (["n", "n"], "Nothing", "beep(frequency, seconds) plays a tone, like beep(440, 0.5)"),
    "play_note": (["note", "n"], "Nothing", "play_note(\"C4\", seconds) plays a musical note"),
    "wait": (["n"], "Nothing", "wait(seconds) pauses the program"),
    "rgb": (["N", "N", "N"], "Text", "rgb(red, green, blue) makes a color from three numbers 0 to 255"),
    "distance": (["n", "n", "n", "n"], "Decimal", "distance(x1, y1, x2, y2) is how far apart two points are"),
}
WINDOW_BUILTINS = set(GFX_BUILTINS) - {"beep", "play_note", "wait", "rgb", "distance"}
SOUND_BUILTINS = {"beep", "play_note"}
for _name, (_kinds, _ret, _help) in GFX_BUILTINS.items():
    BUILTINS[_name] = _help

MAX_ERRORS = 50


class FuncSig:
    def __init__(self, node: N.FuncDef, params: List[Type], ret: Type):
        self.node = node
        self.params = params
        self.ret = ret


class Checker:
    def __init__(self):
        self.errors: List[FairbearError] = []
        self.warnings: List[FairbearError] = []
        self.bindings: Dict[str, N.Let] = {}  # active local declarations; shadowing is forbidden
        self.structs: Dict[str, StructType] = {}
        self.enums: Dict[str, EnumType] = {}
        self.funcs: Dict[str, FuncSig] = {}
        self.variants: Dict[str, List[Tuple[EnumType, int]]] = {}
        self.scopes: List[Dict[str, Type]] = []
        self.ret_type: Optional[Type] = None
        self.in_function = False
        self.in_test = False
        self.loop_depth = 0
        self.func_name = ""
        self.uses_gfx = self.uses_window = self.uses_sound = False
        self.holes: List[Hole] = []        # types still to be worked out, like the items of `[]`
        self.fails_depth = 0               # inside `if it fails:`, where `the problem` exists
        self.uses_args = False

    # --------------------------------------------------------- reporting
    def err(self, node, msg: str, hint: str = None, code: str = "FB200", length: int = 1):
        if len(self.errors) < MAX_ERRORS:
            line = getattr(node, "line", 0)
            col = getattr(node, "col", 0)
            if isinstance(node, N.Name):
                length = len(node.name)
            self.errors.append(FairbearError(code, msg, line, col, length, hint))

    # ------------------------------------------------------------ program
    def check_program(self, prog: N.Program) -> N.Program:
        for i, s in enumerate(prog.structs):
            if self.type_name_taken(s.name, s):
                continue
            st = StructType(s.name)
            st.cid = i
            self.structs[s.name] = st
        for i, e in enumerate(prog.enums):
            if self.type_name_taken(e.name, e):
                continue
            et = EnumType(e.name)
            et.cid = i
            self.enums[e.name] = et
        for s in prog.structs:
            st = self.structs.get(s.name)
            if not st or st.fields:
                continue
            seen = set()
            for f in s.fields:
                if f.name in seen:
                    self.err(f, f"The structure '{s.name}' has two fields called '{f.name}'.")
                seen.add(f.name)
                st.fields.append(f.name)
                st.field_types.append(self.resolve_type(f.type_ref))
            if not s.fields:
                self.err(s, f"The structure '{s.name}' has no fields.",
                         "Add at least one field, like:  name as Text")
        for e in prog.enums:
            et = self.enums.get(e.name)
            if not et or et.variants:
                continue
            for v in e.variants:
                if v.name in et.variants:
                    self.err(v, f"The enum '{e.name}' has two variants called '{v.name}'.")
                    continue
                if v.name in self.structs:
                    self.err(v, f"'{v.name}' is already the name of a structure.")
                et.variants.append(v.name)
                et.payloads.append([self.resolve_type(t) for t in v.payload])
                self.variants.setdefault(v.name, []).append((et, len(et.variants) - 1))
            if not e.variants:
                self.err(e, f"The enum '{e.name}' has no variants.")
        for s in prog.structs:
            st = self.structs.get(s.name)
            if st and self.contains_itself(st, st, set()):
                self.err(s, f"The structure '{s.name}' contains itself, so it would never end.",
                         "Use a list instead, like:  children as list of " + s.name)
        for f in prog.functions:
            if f.name in self.funcs:
                self.err(f, f"There are two functions called '{f.name}'.",
                         "Give each function its own name.")
                continue
            if f.name in self.structs or f.name in self.variants:
                self.err(f, f"'{f.name}' is already the name of a structure or enum variant.")
                continue
            params = [self.resolve_type(p.type_ref) for p in f.params]
            ret = self.resolve_type(f.ret) if f.ret else NOTHING
            self.funcs[f.name] = FuncSig(f, params, ret)
        for f in prog.functions:
            sig = self.funcs.get(f.name)
            if sig and sig.node is f:
                self.check_function(f, sig)
        self.in_function = False
        self.ret_type = None
        self.func_name = ""
        self.scopes = [{}]
        self.check_block(prog.main, new_scope=False)
        self.in_test = True
        for test in prog.tests:
            self.scopes = [{}]
            self.check_block(test.body, new_scope=False)
        self.in_test = False
        if not prog.main and not prog.tests and not self.errors:
            self.err(prog, "This program doesn't do anything yet.",
                     "Try adding a line like:  print \"Hello!\"")
        for h in self.holes:
            if unresolved(h) is h and not self.errors:
                self.err(h.node, "I can't tell what kind of things this empty list will hold.",
                         "Add something to it later on, or say the type, like:  "
                         "let names be a list of Text = []", "FB203")
        if self.errors:
            raise FairbearErrors(self.errors)
        settle_tree(prog)
        prog.struct_types = list(self.structs.values())
        prog.enum_types = list(self.enums.values())
        prog.func_sigs = self.funcs
        prog.uses_gfx = self.uses_gfx
        prog.uses_window = self.uses_window
        prog.uses_sound = self.uses_sound
        prog.uses_args = self.uses_args
        prog.warnings = sorted(self.warnings, key=lambda w: (w.line, w.col))
        return prog

    def type_name_taken(self, name: str, node) -> bool:
        if name in PRIMS or name in self.structs or name in self.enums:
            self.err(node, f"The type name '{name}' is already used.")
            return True
        if not name[:1].isupper():
            self.err(node, f"Type names start with a capital letter: '{name[:1].upper() + name[1:]}'.")
        return False

    def contains_itself(self, target: StructType, t: Type, seen) -> bool:
        if isinstance(t, StructType):
            if id(t) in seen:
                return t is target
            seen.add(id(t))
            for ft in t.field_types:
                if ft is target or self.contains_itself(target, ft, seen):
                    return True
        return False

    def resolve_type(self, ref: Optional[N.TypeRef]) -> Type:
        if ref is None:
            return NOTHING
        if ref.name == "list":
            return ListType(self.resolve_type(ref.elem))
        if ref.name == "dictionary":
            kt = self.resolve_type(ref.key)
            self.check_key_type(ref.key, kt)
            return DictType(kt, self.resolve_type(ref.elem))
        if ref.name in PRIMS:
            return PRIMS[ref.name]
        if ref.name in self.structs:
            return self.structs[ref.name]
        if ref.name in self.enums:
            return self.enums[ref.name]
        if ref.name == "Nothing":
            return NOTHING
        hint = None
        foreign = ref.name.lower() if ref.name.lower() in TYPE_HINTS else \
            did_you_mean(ref.name.lower(), [k for k in TYPE_HINTS if len(k) > 3])
        if foreign:
            hint = f"In Fairbear this type is called {TYPE_HINTS[foreign]}."
        else:
            guess = did_you_mean(ref.name, list(PRIMS) + list(self.structs) + list(self.enums))
            hint = f"Did you mean '{guess}'?" if guess else \
                "The built-in types are Number, Decimal, Text, Boolean and `list of ...`."
        if ref.name in self.variants:
            hint = f"'{ref.name}' is a variant of the enum '{self.variants[ref.name][0][0].name}'; use that as the type."
        self.err(ref, f"I don't know a type called '{ref.name}'.", hint, "FB201", len(ref.name))
        return UNKNOWN

    def check_key_type(self, node, t: Type) -> bool:
        t = deref(t)
        if t is None or t is UNKNOWN or isinstance(t, Hole) or t is TEXT or t is NUMBER:
            return True
        self.err(node, f"Dictionary keys must be Text or a whole Number, not a {t.show()}.",
                 'For example:  {"Ann": 9}  or  {1: "gold", 2: "silver"}', "FB204")
        return False

    # -------------------------------------------------------------- scopes
    def lookup(self, name: str) -> Optional[Type]:
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def declare(self, node, name: str, ty: Type):
        if self.lookup(name) is not None:
            self.err(node, f"There is already a variable called '{name}' here.",
                     f"To change it, use:  set {name} to ...   (or pick a new name)", "FB210",
                     len(name) + 4)
            return
        if name in self.funcs or name in self.structs or name in self.enums or name in self.variants:
            self.err(node, f"'{name}' is already the name of a function or type.",
                     "Pick a different name for this variable.", "FB211")
            return
        self.scopes[-1][name] = ty

    def visible_names(self) -> List[str]:
        names = []
        for s in self.scopes:
            names.extend(s.keys())
        return names + list(self.funcs) + list(BUILTINS)

    # ----------------------------------------------------------- functions
    def check_function(self, f: N.FuncDef, sig: FuncSig):
        self.fails_depth = 0
        self.in_function = True
        self.func_name = f.name
        self.ret_type = sig.ret
        self.loop_depth = 0
        self.scopes = [{}]
        for p, t in zip(f.params, sig.params):
            if p.name in self.scopes[0]:
                self.err(p, f"Two inputs are called '{p.name}'.")
            self.scopes[0][p.name] = t
        self.check_block(f.body, new_scope=False)
        if sig.ret is not NOTHING and not self.always_returns(f.body):
            self.err(f, f"The function '{f.name}' might finish without giving back a {sig.ret.show()}.",
                     "Make sure every path through the function ends with `return ...`.", "FB230",
                     len("function"))

    def always_returns(self, body: List[N.Stmt]) -> bool:
        for s in body:
            if isinstance(s, (N.Return, N.Fail)):
                return True
            if isinstance(s, N.Try) and self.always_returns(s.body) and self.always_returns(s.fails):
                return True
            if isinstance(s, N.If) and s.else_body is not None:
                if all(self.always_returns(b) for _, b in s.branches) and self.always_returns(s.else_body):
                    return True
            if isinstance(s, N.Match):
                complete = s.otherwise is not None or getattr(s, "exhaustive", False)
                bodies = [b for _, b in s.cases] + ([s.otherwise] if s.otherwise is not None else [])
                if complete and all(self.always_returns(b) for b in bodies):
                    return True
            if isinstance(s, N.Repeat) and s.count is None and not self.has_stop(s.body):
                return True
        return False

    def has_stop(self, body: List[N.Stmt]) -> bool:
        for s in body:
            if isinstance(s, N.Stop):
                return True
            if isinstance(s, N.Try) and (self.has_stop(s.body) or self.has_stop(s.fails)):
                return True
            if isinstance(s, N.If):
                if any(self.has_stop(b) for _, b in s.branches) or (s.else_body and self.has_stop(s.else_body)):
                    return True
            if isinstance(s, N.Match):
                if any(self.has_stop(b) for _, b in s.cases) or (s.otherwise and self.has_stop(s.otherwise)):
                    return True
        return False

    # ----------------------------------------------------------- statements
    def warn(self, node, code, message, hint):
        if len(self.warnings) < MAX_ERRORS:
            self.warnings.append(FairbearError(code, message, node.line, node.col, hint=hint))

    def check_block(self, body: List[N.Stmt], new_scope: bool = True, pre: Dict[str, Type] = None):
        if new_scope:
            self.scopes.append(dict(pre or {}))
        declarations = []
        finished = False
        for s in body:
            if finished:
                self.warn(s, "FBW02", "This instruction can never run.",
                          "Move it before the instruction that leaves this block, or remove it.")
            self.check_stmt(s)
            if isinstance(s, N.Let) and s.name not in self.bindings:
                s.was_read = s.was_changed = False
                self.bindings[s.name] = s
                declarations.append((s, finished))
            if not finished:
                finished = isinstance(s, (N.Stop, N.Skip)) or self.always_returns([s])
        for decl, dead in declarations:
            del self.bindings[decl.name]
            if dead or decl.name.startswith("_"):
                continue
            if not decl.was_read:
                self.warn(decl, "FBW01", f"You never use the value of '{decl.name}'.",
                          f"Try `print {decl.name}` to see its value, or check the spelling.")
            elif not decl.constant and not decl.was_changed and decl.value is not None:
                self.warn(decl, "FBW03", f"'{decl.name}' never changes.",
                          "Use `constant` instead of `let` if you want to keep it that way.")
        if new_scope:
            self.scopes.pop()

    def check_stmt(self, s: N.Stmt):
        m = getattr(self, "stmt_" + type(s).__name__)
        m(s)

    def stmt_Let(self, s: N.Let):
        ty = None
        if s.type_ref is not None:
            ty = self.resolve_type(s.type_ref)
            if s.value is not None:
                self.check_expr(s.value, ty)
                s.value = self.coerce(s.value, ty, f"'{s.name}'")
            elif not self.can_default(ty, set()):
                self.err(s, f"'{s.name}' needs a starting value.",
                         f"For example:  let {s.name} be a {ty.show()} = ...")
        else:
            vt = self.check_expr(s.value)
            if vt is NOTHING:
                self.err(s.value, f"This doesn't give back a value, so it can't be stored in '{s.name}'.")
                vt = UNKNOWN
            if vt is None:
                vt = UNKNOWN          # already reported: don't cause more errors later
            ty = vt
        s.ty = ty
        self.declare(s, s.name, ty)

    def can_default(self, t: Type, visiting) -> bool:
        if isinstance(t, (StructType, EnumType)):
            if id(t) in visiting:
                return False
            visiting = visiting | {id(t)}
            if isinstance(t, StructType):
                return all(self.can_default(ft, visiting) for ft in t.field_types)
            return bool(t.payloads) and all(self.can_default(pt, visiting) for pt in t.payloads[0])
        return True

    def stmt_Assign(self, s: N.Assign):
        tt = self.check_target(s.target, "change")
        if tt is None:
            self.check_expr(s.value)
            return
        self.check_expr(s.value, tt)
        s.value = self.coerce(s.value, tt, self.describe_target(s.target))

    def describe_target(self, t: N.Expr) -> str:
        if isinstance(t, N.Name):
            return f"'{t.name}'"
        if isinstance(t, N.Field):
            return f"the field '{t.name}'"
        return "this list item"

    def check_target(self, t: N.Expr, verb: str) -> Optional[Type]:
        """Type of something that can be changed (variable, field, list item)."""
        if isinstance(t, N.Name):
            ty = self.lookup(t.name)
            if ty is UNKNOWN:
                return None
            if ty is None:
                if t.name in self.variants or t.name in self.funcs:
                    self.err(t, f"'{t.name}' isn't a variable, so it can't be changed.")
                else:
                    guess = did_you_mean(t.name, self.visible_names())
                    hint = f"Did you mean '{guess}'?" if guess else \
                        f"Make it first with:  let {t.name} = ..."
                    self.err(t, f"There is no variable called '{t.name}' yet.", hint, "FB212")
                return None
            decl = self.bindings.get(t.name)
            if decl is not None:
                if decl.constant:
                    self.err(t, f"'{t.name}' is a constant, so it can't be changed.",
                             "Use `let` instead of `constant` if you need to change it.", "FB214")
                decl.was_changed = True
            t.ty = ty
            t.kind = "var"
            return ty
        if isinstance(t, N.Field):
            ot = self.check_target(t.obj, verb)
            if ot is None:
                return None
            if not isinstance(ot, StructType):
                self.err(t, f"A {ot.show()} doesn't have fields, so '.{t.name}' can't be {verb}d.")
                return None
            idx = ot.field_index(t.name)
            if idx < 0:
                self.unknown_field(t, ot)
                return None
            t.kind = "field"
            t.index = idx
            t.ty = ot.field_types[idx]
            return t.ty
        if isinstance(t, N.Index):
            ot = self.check_target(t.obj, verb)
            if ot is None:
                self.check_expr(t.index)
                return None
            if ot is TEXT:
                self.err(t, "Text can't be changed one letter at a time.",
                         "Build new text instead, for example with + or {braces}.")
                return None
            if isinstance(ot, DictType):
                self.check_key(t.index, ot)
                t.ty = ot.value
                return ot.value
            if not isinstance(ot, ListType):
                self.err(t, f"A {ot.show()} isn't a list, so it has no items.")
                return None
            self.check_expr(t.index, NUMBER)
            t.index = self.coerce(t.index, NUMBER, "a list position")
            t.ty = ot.elem
            return ot.elem
        self.err(t, "This can't be changed.")
        return None

    def check_key(self, key: N.Expr, dt: DictType) -> None:
        """Check a key used to look something up in a dictionary (fills in the coerced node)."""
        kt = self.check_expr(key, dt.key)
        if kt is None:
            return
        if self.check_key_type(key, kt) and not same(kt, dt.key):
            self.err(key, f"This dictionary's keys are {dt.key.show()}, but this is a {kt.show()}.",
                     "Turn text into a Number with to_number(...), or a Number into text with to_text(...)."
                     if {deref(kt), dt.key} == {TEXT, NUMBER} else None, "FB202")

    def stmt_Print(self, s: N.Print):
        if s.value is not None:
            t = self.check_expr(s.value)
            if t is NOTHING:
                self.err(s.value, "This doesn't give back a value, so there is nothing to print.")

    def check_cond(self, e: N.Expr, what: str):
        t = self.check_expr(e, BOOLEAN)
        if t is not None and t is not BOOLEAN:
            hint = "A condition must be true or false, like:  if score is at least 10"
            if t.is_numeric:
                hint = f"Did you mean to compare it, like:  {what} ... is not 0"
            self.err(e, f"The condition after `{what}` must be true or false, but this is a {t.show()}.",
                     hint, "FB220")

    def stmt_If(self, s: N.If):
        for cond, body in s.branches:
            self.check_cond(cond, "if")
            self.check_block(body)
        if s.else_body is not None:
            self.check_block(s.else_body)

    def stmt_While(self, s: N.While):
        self.check_cond(s.cond, "while")
        self.loop_body(s.body)

    def loop_body(self, body, pre=None):
        self.loop_depth += 1
        self.check_block(body, pre=pre)
        self.loop_depth -= 1

    def stmt_Repeat(self, s: N.Repeat):
        if s.count is not None:
            self.expect(s.count, NUMBER, "The number of repeats")
        self.loop_body(s.body)

    def expect(self, e: N.Expr, ty: Type, what: str) -> Type:
        t = self.check_expr(e, ty)
        if t is not None and not same(t, ty):
            hint = None
            if t is DECIMAL and ty is NUMBER:
                hint = "Turn it into a whole number with round(...)."
            elif t is TEXT and ty is NUMBER:
                hint = "Turn text into a number with to_number(...)."
            self.err(e, f"{what} must be a {ty.show()}, but this is a {t.show()}.", hint, "FB221")
        return t

    def stmt_ForRange(self, s: N.ForRange):
        self.expect(s.start, NUMBER, "The starting number")
        self.expect(s.end, NUMBER, "The ending number")
        self.check_new_name(s, s.var)
        self.loop_body(s.body, {s.var: NUMBER})

    def check_new_name(self, node, name):
        if self.lookup(name) is not None:
            self.err(node, f"There is already a variable called '{name}'.",
                     "Pick a different name for the loop variable.", "FB210")

    def stmt_ForEach(self, s: N.ForEach):
        t = self.check_expr(s.iterable)
        elem = NUMBER
        if isinstance(t, ListType):
            elem = t.elem
        elif isinstance(t, DictType):
            elem = t.key
        elif t is TEXT:
            elem = TEXT
        elif t is not None:
            self.err(s.iterable, f"`for each` needs a list, dictionary or text, but this is a {t.show()}.",
                     "To count, use:  for i from 1 to 10:")
        s.elem_ty = elem
        self.check_new_name(s, s.var)
        names = {s.var: elem}
        if s.position == s.var:
            self.err(s, "Give the item and its position different names.",
                     "For example:  for each score at place in scores:", "FB210")
        elif s.position:
            self.check_new_name(s, s.position)
            names[s.position] = NUMBER
        self.loop_body(s.body, names)

    def stmt_Match(self, s: N.Match):
        t = self.check_expr(s.subject)
        if t is None:
            return
        s.exhaustive = False
        if isinstance(t, EnumType):
            seen = set()
            for pat, body in s.cases:
                pre = {}
                if pat.kind != "variant":
                    self.err(pat, f"This match is on a {t.name}, so each `when` should name one of its "
                                  f"variants: {', '.join(t.variants)}.")
                    self.check_block(body)
                    continue
                if pat.enum_name and pat.enum_name != t.name:
                    self.err(pat, f"'{pat.enum_name}.{pat.name}' isn't a {t.name}.")
                tag = t.tag(pat.name)
                if tag < 0:
                    guess = did_you_mean(pat.name, t.variants)
                    self.err(pat, f"'{pat.name}' isn't a variant of {t.name}.",
                             f"Did you mean '{guess}'?" if guess else f"The variants are: {', '.join(t.variants)}.",
                             "FB240", len(pat.name))
                    self.check_block(body)
                    continue
                if tag in seen:
                    self.err(pat, f"'{pat.name}' is handled twice in this match.")
                seen.add(tag)
                pat.tag = tag
                payload = t.payloads[tag]
                if pat.binds:
                    if not payload:
                        self.err(pat, f"Cannot bind a value for '{pat.name}', because it doesn't carry any.",
                                 f"Write just:  when {pat.name}:", "FB241")
                    elif len(pat.binds) != len(payload):
                        self.err(pat, f"'{pat.name}' carries {len(payload)} value(s), but you named {len(pat.binds)}.",
                                 f"For example:  when {pat.name}({', '.join('v%d' % (i + 1) for i in range(len(payload)))}):")
                    else:
                        for b, bt in zip(pat.binds, payload):
                            if b in pre or self.lookup(b) is not None:
                                self.err(pat, f"The name '{b}' is already used here.", "Pick a different name.")
                            pre[b] = bt
                pat.bind_types = list(pre.values())
                self.check_block(body, pre=pre)
            missing = [v for i, v in enumerate(t.variants) if i not in seen]
            if missing and s.otherwise is None:
                self.err(s, f"Match statement is not exhaustive. Missing variants: {', '.join(missing)}",
                         f"Add 'when {missing[0]}:' cases or use 'otherwise:' to handle remaining cases",
                         "FB242", len("match"))
            s.exhaustive = not missing
            s.enum_type = t
        elif t in (NUMBER, TEXT, BOOLEAN, DECIMAL):
            seen_vals = []
            for pat, body in s.cases:
                if pat.kind != "literal":
                    self.err(pat, f"This match is on a {t.show()}, so each `when` needs a value like "
                                  f"{'1' if t.is_numeric else 'true' if t is BOOLEAN else chr(34) + 'yes' + chr(34)}.")
                    self.check_block(body)
                    continue
                self.check_expr(pat.literal, t)
                pat.literal = self.coerce(pat.literal, t, "this case")
                key = self.literal_key(pat.literal)
                if key in seen_vals:
                    self.err(pat, "This value is handled twice in this match.")
                seen_vals.append(key)
                pat.bind_types = []
                self.check_block(body)
            if t is BOOLEAN and (True in seen_vals and False in seen_vals):
                s.exhaustive = True
            elif s.otherwise is None:
                self.err(s, f"A match on a {t.show()} needs an `otherwise:` case for all the other values.",
                         code="FB243", length=len("match"))
        else:
            self.err(s.subject, f"I can't match on a {t.show()}.",
                     "`match` works with enums, Numbers, Decimals, Text and Booleans.")
        s.subject_ty = t
        if s.otherwise is not None:
            if s.exhaustive:
                self.warn(s, "FBW04", "Every possible value already has a `when` case.",
                          "You can remove the `otherwise` block because it can never run.")
            self.check_block(s.otherwise)

    def literal_key(self, e):
        if isinstance(e, N.Convert):
            e = e.operand
        if isinstance(e, (N.IntLit, N.DecLit, N.BoolLit)):
            return e.value
        if isinstance(e, N.TextLit):
            return "".join(p for p in e.parts if isinstance(p, str))
        return id(e)

    def stmt_Return(self, s: N.Return):
        if not self.in_function:
            if s.value is not None:
                self.err(s, "The main program can't give back a value.",
                         "Use just `return` to end the program early.")
            return
        if s.value is None:
            if self.ret_type is not NOTHING:
                self.err(s, f"'{self.func_name}' must give back a {self.ret_type.show()}.",
                         f"For example:  return ...")
            return
        if self.ret_type is NOTHING:
            t = self.check_expr(s.value)
            self.err(s, f"'{self.func_name}' doesn't say it gives anything back.",
                     f"Add the type after the inputs, like:  function {self.func_name}(...) -> "
                     f"{t.show() if t and t is not NOTHING else 'Number'}:", "FB231")
            return
        self.check_expr(s.value, self.ret_type)
        s.value = self.coerce(s.value, self.ret_type, "the value given back")

    def stmt_Try(self, s: N.Try):
        self.check_block(s.body)
        self.fails_depth += 1
        self.check_block(s.fails)
        self.fails_depth -= 1

    def stmt_Expect(self, s: N.Expect):
        if not self.in_test:
            self.err(s, '`expect` belongs inside a `test "name":` block.')
        self.check_cond(s.cond, "expect")

    def stmt_Fail(self, s: N.Fail):
        t = self.check_expr(s.value)
        if t is NOTHING:
            self.err(s.value, "This doesn't give back a value, so it can't describe the problem.")
        elif t is not None:
            s.value = self.to_text(s.value)

    def stmt_Stop(self, s):
        if self.loop_depth == 0:
            self.err(s, "`stop` can only be used inside a loop.", "It leaves the loop early.")

    def stmt_Skip(self, s):
        if self.loop_depth == 0:
            self.err(s, "`skip` can only be used inside a loop.", "It jumps to the next round of the loop.")

    def stmt_ExprStmt(self, s: N.ExprStmt):
        before = len(self.errors)
        self.check_expr(s.expr)
        if not isinstance(s.expr, N.Call) and len(self.errors) == before:
            self.err(s, "This line has a value, but doesn't do anything with it.",
                     "Did you mean to `print` it, or store it with `let`?")

    def stmt_AddTo(self, s: N.AddTo):
        tt = self.check_target(s.target, "change")
        if tt is None:
            self.check_expr(s.value)
            return
        if tt is TEXT:
            self.check_expr(s.value)
            self.err(s, "`add` puts things into a list, but this is Text.",
                     "To join text, use:  set name to name + \"more\"")
            return
        if isinstance(tt, DictType):
            self.check_expr(s.value)
            self.err(s, "`add` is for lists. To put something in a dictionary, give it a key.",
                     'For example:  set ages["Cy"] to 7')
            return
        if not isinstance(tt, ListType):
            self.check_expr(s.value)
            self.err(s.target, f"`add` needs a list, but this is a {tt.show()}.",
                     "To change a number, use:  increase score by 1")
            return
        vt = self.check_expr(s.value, tt.elem)
        if vt is not None and vt is not UNKNOWN and not same(vt, tt.elem) and not (vt is NUMBER and tt.elem is DECIMAL):
            hint = None
            if same(vt, tt):
                hint = "To add every item from another list, use:  set my_list to my_list + other_list"
            self.err(s.value, f"This list holds {tt.elem.show()} values, so a {vt.show()} can't be added to it.",
                     hint, "FB202")
            return
        s.value = self.coerce(s.value, tt.elem, "the item")
        s.list_ty = tt

    def stmt_Remove(self, s: N.Remove):
        tt = self.check_target(s.target, "change")
        if tt is None:
            return
        if isinstance(tt, DictType):
            if s.index is not None:
                self.err(s, "Dictionaries don't have item positions. Remove an entry by its key.",
                         'For example:  remove "Ann" from ages')
                return
            self.check_key(s.value, tt)
            s.dict_ty = tt
            return
        if not isinstance(tt, ListType):
            self.err(s.target, f"`remove` needs a list, but this is a {tt.show()}.")
            return
        if s.index is not None:
            self.expect(s.index, NUMBER, "The item position")
        else:
            self.check_expr(s.value, tt.elem)
            s.value = self.coerce(s.value, tt.elem, "the list")

    def stmt_ListOp(self, s: N.ListOp):
        tt = self.check_target(s.target, "change")
        if tt is None:
            return
        if isinstance(tt, DictType):
            self.err(s, f"A dictionary keeps things in the order they were added, so it can't be "
                        f"{'sorted' if s.op == 'sort' else 'reversed'}.",
                     f"{s.op.capitalize()} a list of its keys instead:  let names = keys(ages)")
            return
        if not isinstance(tt, ListType):
            self.err(s.target, f"`{s.op}` needs a list, but this is a {tt.show()}.")
            return
        if s.op == "sort" and tt.elem not in (NUMBER, DECIMAL, TEXT):
            self.err(s, f"I can only sort lists of Numbers, Decimals or Text, not {tt.show()}.")

    # ---------------------------------------------------------- coercions
    def coerce(self, e: N.Expr, target: Type, what: str) -> N.Expr:
        t = deref(e.ty)
        target = deref(target)
        if t is None or target is None or t is UNKNOWN or target is UNKNOWN:
            return e
        if same(t, target):
            return e
        if t is NUMBER and target is DECIMAL:
            c = N.Convert(e.line, e.col, "decimal", e)
            c.ty = DECIMAL
            return c
        hint = None
        if target is TEXT:
            hint = "Put the value inside text with braces, like \"{score}\", or use to_text(...)."
        elif target is NUMBER and t is DECIMAL:
            hint = "Turn it into a whole Number with round(...), floor(...) or ceiling(...)."
        elif target is NUMBER and t is TEXT:
            hint = "Turn text into a Number with to_number(...)."
        elif target is DECIMAL and t is TEXT:
            hint = "Turn text into a Decimal with to_decimal(...)."
        elif isinstance(target, ListType) and same(t, target.elem):
            hint = "To put one value into a list, use:  add value to my_list"
        what = what or "this value"
        self.err(e, f"{what[0].upper() + what[1:]} should be a {target.show()}, but this is a {t.show()}.",
                 hint, "FB202", self.span(e))
        return e

    def span(self, e) -> int:
        if isinstance(e, N.Name):
            return len(e.name)
        return 1

    def to_text(self, e: N.Expr) -> N.Expr:
        if e.ty is TEXT:
            return e
        c = N.Convert(e.line, e.col, "text", e)
        c.ty = TEXT
        return c

    # --------------------------------------------------------- expressions
    def check_expr(self, e: N.Expr, expected: Type = None) -> Optional[Type]:
        m = getattr(self, "expr_" + type(e).__name__)
        t = m(e, expected)
        if t is UNKNOWN:
            t = None      # something already reported; callers stay quiet about None
        if isinstance(deref(t), Hole) and expected is not None and not isinstance(deref(expected), Hole):
            same(t, expected)            # a not-yet-known type takes the type that's needed here
        t = deref(t)
        e.ty = t
        return t

    def expr_IntLit(self, e, exp):
        return NUMBER

    def expr_DecLit(self, e, exp):
        return DECIMAL

    def expr_BoolLit(self, e, exp):
        return BOOLEAN

    def expr_Convert(self, e, exp):
        return e.ty

    def expr_TextLit(self, e: N.TextLit, exp):
        for i, p in enumerate(e.parts):
            if not isinstance(p, str):
                t = self.check_expr(p)
                if t is NOTHING:
                    self.err(p, "This doesn't give back a value, so it can't go inside text.")
                elif t is not None:
                    e.parts[i] = self.to_text(p)
        return TEXT

    def expr_ListLit(self, e: N.ListLit, exp):
        if not e.items:
            if isinstance(exp, ListType):
                return exp
            hole = Hole(e)             # worked out later from how the list is used
            self.holes.append(hole)
            return ListType(hole)
        elem_exp = exp.elem if isinstance(exp, ListType) and not isinstance(exp.elem, Hole) else None
        types = [self.check_expr(it, elem_exp) for it in e.items]
        if any(t is None for t in types):
            return None
        if NOTHING in types:
            self.err(e, "Something in this list doesn't give back a value.")
            return None
        elem = elem_exp or types[0]
        if elem_exp is None and all(t.is_numeric for t in types) and DECIMAL in types:
            elem = DECIMAL  # a mix of whole numbers and decimals becomes a list of Decimal
        for i, it in enumerate(e.items):
            e.items[i] = self.coerce(it, elem, "every item in this list")
        return ListType(elem)

    def expr_DictLit(self, e: N.DictLit, exp):
        if isinstance(exp, DictType):
            kexp = None if isinstance(exp.key, Hole) else exp.key
            vexp = None if isinstance(exp.value, Hole) else exp.value
        else:
            kexp = vexp = None
        if not e.keys:
            if isinstance(exp, DictType):
                return exp
            k, v = Hole(e), Hole(e)           # worked out later from how it's used
            self.holes += [k, v]
            return DictType(k, v)
        kts = [self.check_expr(k, kexp) for k in e.keys]
        vts = [self.check_expr(v, vexp) for v in e.values]
        if any(t is None for t in kts + vts):
            return None
        if NOTHING in kts + vts:
            self.err(e, "Something in this dictionary doesn't give back a value.")
            return None
        kt = kexp or kts[0]
        if not self.check_key_type(e.keys[0], kt):
            return None
        vt = vexp or vts[0]
        if vexp is None and all(t.is_numeric for t in vts) and DECIMAL in vts:
            vt = DECIMAL
        seen = set()
        for i, k in enumerate(e.keys):
            e.keys[i] = self.coerce(k, kt, "every key in this dictionary")
            fixed = isinstance(k, N.IntLit) or (isinstance(k, N.TextLit) and all(isinstance(p, str) for p in k.parts))
            if fixed:
                lk = (type(k).__name__, self.literal_key(k))
                if lk in seen:
                    self.err(k, "This key appears twice in the dictionary.",
                             "Each key can only be in a dictionary once.", "FB205")
                seen.add(lk)
        for i, v in enumerate(e.values):
            e.values[i] = self.coerce(v, vt, "every value in this dictionary")
        return DictType(kt, vt)

    def expr_Name(self, e: N.Name, exp):
        t = self.lookup(e.name)
        if t is not None:
            if e.name in self.bindings:
                self.bindings[e.name].was_read = True
            e.kind = "var"
            return t
        v = self.resolve_variant(e, e.name, exp)
        if v is not None:
            et, tag = v
            if et.payloads[tag]:
                self.err(e, f"'{e.name}' needs {len(et.payloads[tag])} value(s) inside it.",
                         f"For example:  {e.name}(...)")
            e.kind = "variant"
            e.enum_type, e.tag = et, tag
            return et
        if e.name in self.funcs or e.name in BUILTINS:
            self.err(e, f"'{e.name}' is a function, so it needs ( ) to run it.", f"For example:  {e.name}(...)")
            return None
        if e.name in self.structs:
            self.err(e, f"'{e.name}' is a structure. Make one by giving its fields: {e.name}(...)")
            return None
        guess = did_you_mean(e.name, self.visible_names())
        if guess:
            hint = f"Did you mean '{guess}'?"
        elif self.in_function:
            hint = (f"Functions can only see their own inputs and variables. "
                    f"If '{e.name}' is in the main program, pass it in as an input.")
        else:
            hint = f"Make it first with:  let {e.name} = ..."
        self.err(e, f"Undefined variable '{e.name}'.", hint, "FB204")
        return None

    def resolve_variant(self, node, name: str, exp: Type = None):
        opts = self.variants.get(name)
        if not opts:
            return None
        if len(opts) == 1:
            return opts[0]
        if isinstance(exp, EnumType):
            for et, tag in opts:
                if et is exp:
                    return et, tag
        names = " or ".join(f"{et.name}.{name}" for et, _ in opts)
        self.err(node, f"More than one enum has a variant called '{name}'.",
                 f"Say which one you mean: {names}")
        return opts[0]

    def unknown_field(self, e: N.Field, st: StructType):
        guess = did_you_mean(e.name, st.fields)
        self.err(e, f"A {st.name} doesn't have a field called '{e.name}'.",
                 f"Did you mean '{guess}'?" if guess else f"Its fields are: {', '.join(st.fields)}.",
                 "FB205", len(e.name))

    def expr_Field(self, e: N.Field, exp):
        if isinstance(e.obj, N.Name) and self.lookup(e.obj.name) is None and e.obj.name in self.enums:
            et = self.enums[e.obj.name]
            tag = et.tag(e.name)
            if tag < 0:
                guess = did_you_mean(e.name, et.variants)
                self.err(e, f"The enum {et.name} has no variant called '{e.name}'.",
                         f"Did you mean '{guess}'?" if guess else f"Its variants are: {', '.join(et.variants)}.",
                         "FB206", len(e.name))
                return None
            if et.payloads[tag]:
                self.err(e, f"'{et.name}.{e.name}' needs {len(et.payloads[tag])} value(s) inside it.",
                         f"For example:  {et.name}.{e.name}(...)")
            e.kind = "variant"
            e.enum_type, e.tag = et, tag
            return et
        ot = self.check_expr(e.obj)
        if ot is None:
            return None
        if isinstance(ot, StructType):
            idx = ot.field_index(e.name)
            if idx < 0:
                self.unknown_field(e, ot)
                return None
            e.kind = "field"
            e.index = idx
            return ot.field_types[idx]
        if isinstance(ot, ListType) and e.name in ("length", "size", "count"):
            self.err(e, "Lists don't have fields.", "To count the items, use:  length of my_list")
            return None
        if isinstance(ot, DictType):
            if e.name in ("keys", "values"):
                self.err(e, "Dictionaries don't have fields.", f"Use the function instead:  {e.name}(...)")
            elif e.name in ("length", "size", "count"):
                self.err(e, "Dictionaries don't have fields.", "To count the entries, use:  length of my_dictionary")
            else:
                self.err(e, "Dictionaries don't have fields. Look a value up with [ ] and its key.",
                         f'For example:  my_dictionary["{e.name}"]')
            return None
        self.err(e, f"A {ot.show()} doesn't have fields, so '.{e.name}' doesn't work here.")
        return None

    def expr_Index(self, e: N.Index, exp):
        ot = self.check_expr(e.obj)
        if isinstance(ot, DictType):
            self.check_key(e.index, ot)
            return ot.value
        self.check_expr(e.index, NUMBER)
        if e.index.ty is not None and e.index.ty is not NUMBER:
            self.err(e.index, f"A position in a list must be a whole Number, but this is a {e.index.ty.show()}.",
                     "Positions start at 1: the first item is my_list[1].")
        if ot is None:
            return None
        if isinstance(ot, ListType):
            return ot.elem
        if ot is TEXT:
            return TEXT
        self.err(e, f"A {ot.show()} isn't a list, so it has no items.")
        return None

    def expr_Length(self, e: N.Length, exp):
        t = self.check_expr(e.operand)
        if t is not None and not (isinstance(t, (ListType, DictType)) or t is TEXT):
            self.err(e, f"`length of` works on lists, dictionaries and text, but this is a {t.show()}.")
        return NUMBER

    def expr_Ask(self, e: N.Ask, exp):
        if e.prompt is not None:
            t = self.check_expr(e.prompt)
            if t is not None and t is not NOTHING:
                e.prompt = self.to_text(e.prompt)
        return {"text": TEXT, "number": NUMBER, "decimal": DECIMAL}[e.kind]

    def expr_Problem(self, e: N.Problem, exp):
        if self.fails_depth == 0:
            self.err(e, "`the problem` only exists inside an `if it fails:` block.",
                     "It's the message saying what went wrong in the `try:` block.", "FB270", len("the problem"))
        return TEXT

    def expr_Random(self, e: N.Random, exp):
        self.expect(e.low, NUMBER, "The lowest random number")
        self.expect(e.high, NUMBER, "The highest random number")
        return NUMBER

    def expr_Unary(self, e: N.Unary, exp):
        if e.op == "not":
            t = self.check_expr(e.operand, BOOLEAN)
            if t is not None and t is not BOOLEAN:
                self.err(e, f"`not` needs true or false, but this is a {t.show()}.")
            return BOOLEAN
        t = self.check_expr(e.operand)
        if t is not None and not t.is_numeric:
            self.err(e, f"Only numbers can be negative, but this is a {t.show()}.")
            return NUMBER
        return t

    def expr_Binary(self, e: N.Binary, exp):
        op = e.op
        if op in ("and", "or"):
            for side in (e.left, e.right):
                t = self.check_expr(side, BOOLEAN)
                if t is not None and t is not BOOLEAN:
                    self.err(side, f"Both sides of `{op}` must be true or false, but this is a {t.show()}.",
                             "Compare it first, like:  x is 5 and y is 6")
            return BOOLEAN
        lt = self.check_expr(e.left)
        if isinstance(lt, Hole) and op not in ("has", "contains"):
            rt = self.check_expr(e.right)
            if rt is not None:
                same(lt, rt)              # `x + 1` with x not known yet: x is a Number
            lt = deref(lt)
            e.left.ty = lt
            if isinstance(lt, Hole):
                return BOOLEAN if op in ("==", "!=", "<", ">", "<=", ">=") else None
            return self.binary_types(e, op, lt, rt)
        if op in ("has", "contains") and isinstance(lt, DictType):
            self.check_key(e.right, lt)
            e.op = "has"
            return BOOLEAN
        if op == "has":
            self.check_expr(e.right)
            if lt is not None:
                self.err(e, f"`has` looks for a key in a dictionary, but this is a {lt.show()}.",
                         "For lists and text, use `contains`, like:  if names contains \"Ann\"")
            return BOOLEAN
        if isinstance(lt, ListType):
            rt = self.check_expr(e.right, lt.elem if op == "contains" else lt)
        elif isinstance(lt, DictType):
            rt = self.check_expr(e.right, lt)
        else:
            rt = self.check_expr(e.right, lt if lt is not None and lt.is_numeric else None)
        if isinstance(rt, Hole) and lt is not None:
            same(rt, lt)
            rt = deref(rt)
            e.right.ty = rt
        return self.binary_types(e, op, lt, rt)

    def binary_types(self, e: N.Binary, op: str, lt, rt):
        if lt is None or rt is None:
            return BOOLEAN if op in ("==", "!=", "<", ">", "<=", ">=", "contains") else lt or rt
        if NOTHING in (lt, rt):
            self.err(e, "One side doesn't give back a value, so it can't be used here.")
            return None
        w = e.word or op
        if op == "+":
            if lt is TEXT or rt is TEXT:
                e.left = self.to_text(e.left)
                e.right = self.to_text(e.right)
                e.kind = "text"
                return TEXT
            if isinstance(lt, ListType) and same(lt, rt):
                e.kind = "list"
                return lt
        if op in ("+", "-", "*", "/"):
            if lt.is_numeric and rt.is_numeric:
                if op == "/" or lt is DECIMAL or rt is DECIMAL:
                    e.left = self.coerce(e.left, DECIMAL, "")
                    e.right = self.coerce(e.right, DECIMAL, "")
                    e.kind = "decimal"
                    return DECIMAL
                e.kind = "number"
                return NUMBER
            self.err(e, f"Cannot apply '{w}' to {lt.show()} and {rt.show()}",
                     "Text can only be joined with + (plus)." if TEXT in (lt, rt) else
                     "Both sides must be numbers.", "FB207", len(str(w)))
            return NUMBER
        if op == "mod":
            if lt is NUMBER and rt is NUMBER:
                return NUMBER
            self.err(e, f"`mod` needs two whole Numbers, not {lt.show()} and {rt.show()}.",
                     "`a mod b` is the remainder after dividing a by b.", "FB207")
            return NUMBER
        if op in ("==", "!="):
            if lt.is_numeric and rt.is_numeric:
                if lt is not rt:
                    e.left = self.coerce(e.left, DECIMAL, "")
                    e.right = self.coerce(e.right, DECIMAL, "")
                return BOOLEAN
            if not same(lt, rt):
                self.err(e, f"I can't compare a {lt.show()} with a {rt.show()}; they are different kinds of value.",
                         "Both sides of `is` must be the same type.", "FB208")
            return BOOLEAN
        if op in ("<", ">", "<=", ">="):
            if lt.is_numeric and rt.is_numeric:
                if lt is not rt:
                    e.left = self.coerce(e.left, DECIMAL, "")
                    e.right = self.coerce(e.right, DECIMAL, "")
                return BOOLEAN
            if lt is TEXT and rt is TEXT:
                return BOOLEAN
            self.err(e, f"Cannot apply '{w}' to {lt.show()} and {rt.show()}",
                     "Only numbers (or two pieces of Text, alphabetically) can be compared this way.", "FB207")
            return BOOLEAN
        if op == "contains":
            if isinstance(lt, ListType):
                e.right = self.coerce(e.right, lt.elem, "the thing to look for")
                return BOOLEAN
            if lt is TEXT:
                if rt is not TEXT:
                    self.err(e.right, f"Text can only contain Text, but this is a {rt.show()}.")
                return BOOLEAN
            self.err(e, f"`contains` works on lists, dictionaries and text, but this is a {lt.show()}.")
            return BOOLEAN
        raise AssertionError(op)

    # -------------------------------------------------------------- calls
    def expr_Call(self, e: N.Call, exp):
        callee = e.callee
        if e.labels and not (isinstance(callee, N.Name) and callee.name in self.structs):
            self.err(e.labels[0], "Named values are only for structures.",
                     "For a function, give just the values, in order.", "FB251")
            return None
        if isinstance(callee, N.Field):
            if isinstance(callee.obj, N.Name) and callee.obj.name in self.enums and self.lookup(callee.obj.name) is None:
                et = self.enums[callee.obj.name]
                tag = et.tag(callee.name)
                if tag < 0:
                    self.err(callee, f"The enum {et.name} has no variant called '{callee.name}'.",
                             f"Its variants are: {', '.join(et.variants)}.", "FB206", len(callee.name))
                    self.check_args(e.args, [])
                    return None
                return self.variant_call(e, et, tag, f"{et.name}.{callee.name}")
            self.err(callee, "Only functions can be called with ( ).",
                     "Fairbear doesn't have methods; call a function with the value instead.")
            for a in e.args:
                self.check_expr(a)
            return None
        name = callee.name
        if self.lookup(name) is not None:
            self.err(callee, f"'{name}' is a variable, not a function, so it can't be called with ( ).")
            return None
        if name in self.funcs:
            sig = self.funcs[name]
            e.kind = "func"
            e.sig = sig
            if len(e.args) != len(sig.params):
                self.err(e, f"'{name}' needs {len(sig.params)} input(s), but got {len(e.args)}.",
                         f"It is defined as: function {name}({', '.join(p.name + ' as ' + p.type_ref.show() for p in sig.node.params)})",
                         "FB250", len(name))
                for a in e.args:
                    self.check_expr(a)
                return sig.ret
            for i, (a, pt) in enumerate(zip(e.args, sig.params)):
                self.check_expr(a, pt)
                e.args[i] = self.coerce(a, pt, f"input '{sig.node.params[i].name}' of '{name}'")
            return sig.ret
        if name in self.structs:
            st = self.structs[name]
            e.kind = "struct"
            e.struct_type = st
            if not e.args:
                if not self.can_default(st, set()):
                    self.err(e, f"'{name}()' needs its fields filled in.")
                return st
            # Keep expressions in source order; map fields to evaluated arguments.
            if e.labels:
                sources = [None] * len(st.fields)
                for i, label in enumerate(e.labels):
                    k = st.field_index(label.name)
                    if k < 0:
                        guess = did_you_mean(label.name, st.fields)
                        self.err(label, f"A {name} has no field called '{label.name}'.",
                                 f"Did you mean '{guess}'?" if guess else f"Fields: {', '.join(st.fields)}.",
                                 "FB251", len(label.name))
                        continue
                    if sources[k] is not None:
                        self.err(label, f"You gave '{label.name}' twice.",
                                 "Give each field just once.", "FB251", len(label.name))
                        continue
                    sources[k] = i
                    ft = st.field_types[k]
                    self.check_expr(e.args[i], ft)
                    e.args[i] = self.coerce(e.args[i], ft, f"the field '{label.name}'")
                for k, src in enumerate(sources):
                    if src is None and not self.can_default(st.field_types[k], set()):
                        self.err(e, f"Give the field '{st.fields[k]}' a value.")
                e.field_sources = sources
                return st
            e.field_sources = list(range(len(e.args)))
            if len(e.args) != len(st.fields):
                self.err(e, f"A {name} has {len(st.fields)} field(s) ({', '.join(st.fields)}), but {len(e.args)} value(s) were given.",
                         f"Give one value per field, in order: {name}({', '.join(st.fields)})", "FB251", len(name))
                for a in e.args:
                    self.check_expr(a)
                return st
            for i, (a, ft) in enumerate(zip(e.args, st.field_types)):
                self.check_expr(a, ft)
                e.args[i] = self.coerce(a, ft, f"the field '{st.fields[i]}'")
            return st
        v = self.resolve_variant(callee, name, exp)
        if v is not None:
            return self.variant_call(e, v[0], v[1], name)
        if name in BUILTINS:
            return self.builtin_call(e, name)
        guess = did_you_mean(name, list(self.funcs) + list(BUILTINS) + list(self.structs) + list(self.variants))
        self.err(callee, f"I don't know a function called '{name}'.",
                 f"Did you mean '{guess}'?" if guess else "Make it with:  function " + name + "(...):",
                 "FB252", len(name))
        for a in e.args:
            self.check_expr(a)
        return None

    def variant_call(self, e: N.Call, et: EnumType, tag: int, shown: str):
        payload = et.payloads[tag]
        e.kind = "variant"
        e.enum_type, e.tag = et, tag
        if len(e.args) != len(payload):
            if not payload:
                self.err(e, f"'{shown}' doesn't carry any values, so it doesn't need ( ).",
                         f"Write just:  {shown}")
            else:
                self.err(e, f"'{shown}' carries {len(payload)} value(s), but got {len(e.args)}.")
            for a in e.args:
                self.check_expr(a)
            return et
        for i, (a, pt) in enumerate(zip(e.args, payload)):
            self.check_expr(a, pt)
            e.args[i] = self.coerce(a, pt, f"the value inside '{shown}'")
        return et

    def check_args(self, args, types):
        for a in args:
            self.check_expr(a)

    def gfx_call(self, e: N.Call, name: str):
        from . import graphics as G
        kinds, ret, help_ = GFX_BUILTINS[name]
        if name in WINDOW_BUILTINS:
            self.uses_window = True
        if name in SOUND_BUILTINS:
            self.uses_sound = True
        self.uses_gfx = True
        rtype = {"Nothing": NOTHING, "Boolean": BOOLEAN, "Number": NUMBER, "Decimal": DECIMAL, "Text": TEXT}[ret]
        if len(e.args) != len(kinds):
            self.err(e, f"'{name}' needs {len(kinds)} input(s), but got {len(e.args)}.", help_, "FB250", len(name))
            for a in e.args:
                self.check_expr(a)
            return rtype
        for i, (a, kind) in enumerate(zip(e.args, kinds)):
            t = self.check_expr(a)
            if t is None or t is UNKNOWN:
                continue
            if kind == "n":
                if t.is_numeric:
                    e.args[i] = self.coerce(a, DECIMAL, "")
                else:
                    self.err(a, f"'{name}' needs a number here, but this is a {t.show()}.", help_, "FB253")
            elif kind == "N":
                if t is not NUMBER:
                    self.err(a, f"'{name}' needs a whole Number here, but this is a {t.show()}.", help_, "FB253")
            elif kind == "a":
                if t is NOTHING:
                    self.err(a, "This doesn't give back a value.")
                else:
                    e.args[i] = self.to_text(a)
            else:
                if t is not TEXT:
                    self.err(a, f"'{name}' needs a {kind} name in quotes here, like "
                                f"{ {'color': chr(34) + 'red' + chr(34), 'key': chr(34) + 'space' + chr(34), 'note': chr(34) + 'C4' + chr(34)}[kind] }.",
                             help_, "FB253")
                    continue
                if isinstance(a, N.TextLit) and all(isinstance(p, str) for p in a.parts):
                    lit = "".join(a.parts)
                    if kind == "color" and G.color_value(lit) is None:
                        names = list(G.COLORS) + list(G.COLOR_ALIASES)
                        guess = did_you_mean(G.normalize(lit), names)
                        self.err(a, f"I don't know the color \"{lit}\".",
                                 f"Did you mean \"{guess}\"?" if guess else
                                 "Try a name like \"red\", \"sky blue\" or \"#ff8800\", or use rgb(255, 136, 0).",
                                 "FB260", len(lit) + 2)
                    elif kind == "key" and G.key_index(lit) is None:
                        guess = did_you_mean(G.normalize(lit), G.KEYS + list(G.KEY_ALIASES))
                        self.err(a, f"I don't know the key \"{lit}\".",
                                 f"Did you mean \"{guess}\"?" if guess else
                                 "Keys are letters, digits, \"left\", \"right\", \"up\", \"down\", "
                                 "\"space\", \"enter\", \"escape\" and \"shift\".", "FB261", len(lit) + 2)
                    elif kind == "note" and G.note_frequency(lit) is None:
                        self.err(a, f"I don't know the note \"{lit}\".",
                                 "Notes look like \"C4\" (middle C), \"F#3\" or \"Bb5\".", "FB262", len(lit) + 2)
        e.kind = "builtin"
        e.builtin = name
        return rtype

    def sys_call(self, e: N.Call, name: str):
        kinds, ret = SYS_BUILTINS[name]
        rtype = {"Nothing": NOTHING, "Boolean": BOOLEAN, "Text": TEXT, "Decimal": DECIMAL,
                 "Number": NUMBER, "list of Text": ListType(TEXT)}[ret]
        e.kind = "builtin"
        e.builtin = name
        if len(e.args) != len(kinds):
            self.err(e, f"'{name}' needs {len(kinds)} input(s), but got {len(e.args)}.", BUILTINS[name],
                     "FB250", len(name))
            for a in e.args:
                self.check_expr(a)
            return rtype
        for i, (a, kind) in enumerate(zip(e.args, kinds)):
            t = self.check_expr(a, TEXT if kind == "T" else NUMBER if kind == "N" else None)
            if t is None:
                continue
            if kind == "a":
                if t is NOTHING:
                    self.err(a, "This doesn't give back a value.")
                else:
                    e.args[i] = self.to_text(a)
            elif kind == "T" and t is not TEXT:
                self.err(a, f"'{name}' needs Text here, like \"notes.txt\", but this is a {t.show()}.",
                         BUILTINS[name], "FB253")
            elif kind == "N" and t is not NUMBER:
                self.err(a, f"'{name}' needs a whole Number here, but this is a {t.show()}.", BUILTINS[name], "FB253")
        if name == "arguments":
            self.uses_args = True
        return rtype

    def builtin_call(self, e: N.Call, name: str):
        if name in GFX_BUILTINS:
            return self.gfx_call(e, name)
        if name in SYS_BUILTINS:
            return self.sys_call(e, name)
        e.kind = "builtin"
        e.builtin = name
        arity = {"min": 2, "max": 2, "power": 2, "split": 2, "join": 2, "decimals": 2}.get(name, 1)
        if len(e.args) != arity:
            self.err(e, f"'{name}' needs {arity} input(s), but got {len(e.args)}.", BUILTINS[name], "FB250", len(name))
            for a in e.args:
                self.check_expr(a)
            return NUMBER if name not in ("to_text", "uppercase", "lowercase", "trim", "join", "decimals") else TEXT
        ts = [self.check_expr(a) for a in e.args]
        if any(t is None for t in ts):
            return None

        def bad(i, want):
            self.err(e.args[i], f"'{name}' needs {want}, but this is a {ts[i].show()}.", BUILTINS[name], "FB253")

        if name in ("round", "floor", "ceiling"):
            if not ts[0].is_numeric:
                bad(0, "a number")
            elif ts[0] is NUMBER:
                e.args[0] = self.coerce(e.args[0], DECIMAL, "")
            return NUMBER
        if name == "abs":
            if not ts[0].is_numeric:
                bad(0, "a number")
                return NUMBER
            return ts[0]
        if name == "sqrt":
            if not ts[0].is_numeric:
                bad(0, "a number")
            else:
                e.args[0] = self.coerce(e.args[0], DECIMAL, "")
            return DECIMAL
        if name in ("min", "max", "power"):
            for i in range(2):
                if not ts[i].is_numeric:
                    bad(i, "a number")
                    return NUMBER
            if ts[0] is NUMBER and ts[1] is NUMBER:
                return NUMBER
            e.args[0] = self.coerce(e.args[0], DECIMAL, "")
            e.args[1] = self.coerce(e.args[1], DECIMAL, "")
            return DECIMAL
        if name == "to_number":
            if ts[0] is NUMBER:
                return NUMBER
            if ts[0] is DECIMAL:
                self.err(e, "To turn a Decimal into a whole Number, use round(...), floor(...) or ceiling(...).")
                return NUMBER
            if ts[0] is not TEXT:
                bad(0, "Text")
            return NUMBER
        if name == "to_decimal":
            if ts[0] is NUMBER:
                e.args[0] = self.coerce(e.args[0], DECIMAL, "")
            elif ts[0] not in (TEXT, DECIMAL):
                bad(0, "Text or a number")
            return DECIMAL
        if name == "to_text":
            e.args[0] = self.to_text(e.args[0])
            return TEXT
        if name in ("uppercase", "lowercase", "trim"):
            if ts[0] is not TEXT:
                bad(0, "Text")
            return TEXT
        if name == "split":
            for i in range(2):
                if ts[i] is not TEXT:
                    bad(i, "Text")
            return ListType(TEXT)
        if name == "decimals":
            if not ts[0].is_numeric:
                bad(0, "a number")
            else:
                e.args[0] = self.coerce(e.args[0], DECIMAL, "")
            if ts[1] is not NUMBER:
                bad(1, "a whole Number of decimal places")
            return TEXT
        if name in ("keys", "values"):
            if not isinstance(ts[0], DictType):
                bad(0, "a dictionary")
                return None
            return ListType(ts[0].key if name == "keys" else ts[0].value)
        if name == "join":
            if not same(ts[0], ListType(TEXT)):
                bad(0, "a list of Text")
            if ts[1] is not TEXT:
                bad(1, "Text")
            return TEXT
        raise AssertionError(name)


def settle_tree(root) -> None:
    """Replace every not-yet-known type in the checked tree with what it turned out to be."""
    seen = set()
    stack = [root]
    while stack:
        obj = stack.pop()
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if isinstance(obj, list):
            for i, v in enumerate(obj):
                if isinstance(v, Type):
                    obj[i] = settle(v)
                elif isinstance(v, (list, tuple, N.Node)):
                    stack.append(v)
            continue
        if isinstance(obj, tuple):
            stack.extend(v for v in obj if isinstance(v, (list, tuple, N.Node)))
            continue
        for k, v in vars(obj).items():
            if isinstance(v, Type):
                setattr(obj, k, settle(v))
            elif isinstance(v, (list, tuple, N.Node)):
                stack.append(v)


def check(prog: N.Program) -> N.Program:
    return Checker().check_program(prog)
