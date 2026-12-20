"""Recursive-descent parser: tokens -> syntax tree (fairbear.nodes).

The parser is also the first teacher: when something looks like Python,
JavaScript or C, it says so and shows the Fairbear way.
"""

from __future__ import annotations

from typing import List, Optional

from . import nodes as N
from .diagnostics import FairbearError
from .lexer import KEYWORDS, Token, tokenize

# Soft words start a statement only when followed by something that can't be
# the start of a call / assignment (so `add(1, 2)` still calls a function).
STATEMENT_WORDS = {"add", "remove", "increase", "decrease", "sort", "reverse"}

FOREIGN_WORDS = {
    "def": "Fairbear makes functions with `function`, like:  function greet(name as Text):",
    "fn": "Fairbear makes functions with `function`.",
    "func": "Fairbear makes functions with `function`.",
    "elif": "Fairbear writes this as `else if`.",
    "elsif": "Fairbear writes this as `else if`.",
    "var": "Fairbear makes variables with `let`, like:  let score = 0",
    "const": "Use `constant`, like:  constant MAX_LIVES = 3",
    "int": "Fairbear makes variables with `let`, like:  let score = 0",
    "class": "Fairbear groups values with `structure`.",
    "struct": "Fairbear groups values with `structure`.",
    "break": "Fairbear leaves a loop early with `stop`.",
    "continue": "Fairbear jumps to the next round of a loop with `skip`.",
    "switch": "Fairbear chooses between cases with `match` and `when`.",
    "label": "Labels and `go to` were removed. Use `while`, `repeat` or `for` loops instead.",
    "go": "`go to` was removed. Use `while`, `repeat` or `for` loops instead.",
    "goto": "`go to` was removed. Use `while`, `repeat` or `for` loops instead.",
    "input": "To read what the user types, use `ask`, like:  let name = ask \"Your name?\"",
    "import": "To use code from another file, write at the top:  use \"other_file.farrin\"",
    "include": "To use code from another file, write at the top:  use \"other_file.farrin\"",
    "require": "To use code from another file, write at the top:  use \"other_file.farrin\"",
    "except": "Fairbear catches problems with `try:` and then `if it fails:`.",
    "catch": "Fairbear catches problems with `try:` and then `if it fails:`.",
    "finally": "Fairbear has `try:` and `if it fails:`. Code that should always run goes after both.",
    "raise": "To report a problem yourself, use `fail`, like:  fail \"The age can't be negative.\"",
    "throw": "To report a problem yourself, use `fail`, like:  fail \"The age can't be negative.\"",
}


class Parser:
    def __init__(self, tokens: List[Token]):
        self.toks = tokens
        self.i = 0
        self.in_test = False

    # ------------------------------------------------------------ helpers
    @property
    def tok(self) -> Token:
        return self.toks[self.i]

    def peek(self, off: int = 1) -> Token:
        j = min(self.i + off, len(self.toks) - 1)
        return self.toks[j]

    def next(self) -> Token:
        t = self.toks[self.i]
        if self.i < len(self.toks) - 1:
            self.i += 1
        return t

    def error(self, msg: str, hint: str = None, tok: Token = None, code: str = "FB100"):
        t = tok or self.tok
        raise FairbearError(code, msg, t.line, t.col, t.length, hint)

    def describe(self, t: Token) -> str:
        if t.kind == "NEWLINE":
            return "the end of the line"
        if t.kind == "EOF":
            return "the end of the file"
        if t.kind == "INDENT":
            return "an indented line"
        if t.kind == "DEDENT":
            return "the end of the block"
        if t.kind == "STR":
            return "some text"
        if t.kind in ("INT", "DEC"):
            return f"the number {t.value}"
        return f"'{t.value}'"

    def accept_op(self, op: str) -> bool:
        if self.tok.is_op(op):
            self.next()
            return True
        return False

    def accept_word(self, word: str) -> bool:
        if self.tok.is_word(word):
            self.next()
            return True
        return False

    def expect_op(self, op: str, hint: str = None) -> Token:
        if not self.tok.is_op(op):
            if op == ":" and self.tok.is_op("{"):
                self.error("Fairbear doesn't use { } around blocks.",
                           "End this line with ':' and indent the lines inside it by 4 spaces.")
            if op == ":" and self.tok.kind == "NEWLINE":
                self.error("I expected a ':' at the end of this line.",
                           hint or "Lines that start a block (if, while, for, function...) end with ':'")
            self.error(f"I expected '{op}' here, but found {self.describe(self.tok)}.", hint)
        return self.next()

    def expect_word(self, word: str, hint: str = None) -> Token:
        if not self.tok.is_word(word):
            self.error(f"I expected the word '{word}' here, but found {self.describe(self.tok)}.", hint)
        return self.next()

    def expect_name(self, what: str = "a name") -> Token:
        t = self.tok
        if t.kind != "NAME":
            self.error(f"I expected {what} here, but found {self.describe(t)}.")
        if t.value in KEYWORDS:
            self.error(f"'{t.value}' is a Fairbear keyword, so it can't be used as {what}.",
                       "Pick a different name, for example by adding a word: "
                       f"'my_{t.value}'.")
        return self.next()

    def end_of_line(self):
        if self.tok.kind == "NEWLINE":
            self.next()
            return
        if self.tok.kind in ("EOF", "DEDENT"):
            return
        if self.tok.is_op("="):
            self.error("A single '=' can't be used here.",
                       "To compare two values, use `is`, like:  if score is 10")
        self.error(f"I didn't expect {self.describe(self.tok)} here.",
                   "Each instruction goes on its own line.")

    # ------------------------------------------------------------ program
    def parse_program(self) -> N.Program:
        funcs, structs, enums, main, uses = [], [], [], [], []
        tests = []
        program_tok = None
        loose: List[N.Stmt] = []
        while self.tok.kind != "EOF":
            t = self.tok
            if t.kind == "NEWLINE":
                self.next()
                continue
            if t.kind == "INDENT":
                self.error("This line is indented, but it isn't inside a block.",
                           "Move it all the way to the left, or put it under a line ending with ':'.")
            if t.is_word("use") and self.peek().kind == "STR":
                self.next()
                p = self.next()
                if len(p.value) != 1 or not isinstance(p.value[0], str):
                    self.error("The file name after `use` can't contain {braces}.", tok=p)
                uses.append(N.Use(t.line, t.col, p.value[0]))
                self.end_of_line()
            elif t.is_word("function"):
                funcs.append(self.function())
            elif t.is_word("structure"):
                structs.append(self.structure())
            elif t.is_word("enum"):
                enums.append(self.enum())
            elif t.is_word("test") and self.peek().kind == "STR":
                self.next()
                name = self.next()
                if len(name.value) != 1 or not isinstance(name.value[0], str) or not name.value[0].strip():
                    self.error('Give the test a plain, nonempty name, like `test "adding works":`.', tok=name)
                self.in_test = True
                tests.append(N.Test(t.line, t.col, name.value[0], self.block("test")))
                self.in_test = False
            elif t.is_word("program"):
                if program_tok:
                    self.error("There can only be one `program:` block.")
                program_tok = self.next()
                main = self.block("program")
            else:
                loose.append(self.statement())
        if program_tok and loose:
            s = loose[0]
            raise FairbearError(
                "FB101", "This instruction is outside of the `program:` block.", s.line, s.col, 1,
                "Either move it inside `program:` (indented), or remove the `program:` line "
                "and write everything at the top level.")
        if not program_tok:
            main = loose
        return N.Program(self.toks[0].line - self.toks[0].line % (1 << 20) + 1 if self.toks else 1,
                         1, funcs, structs, enums, main, uses, tests)

    def type_ref(self) -> N.TypeRef:
        t = self.tok
        if t.is_word("a", "an") and self.peek().kind == "NAME":
            self.next()
            t = self.tok
        if t.is_word("list") and self.peek().is_word("of"):
            self.next()
            self.next()
            return N.TypeRef(t.line, t.col, "list", self.type_ref())
        if t.is_word("dictionary") and self.peek().is_word("of"):
            self.next()
            self.next()
            key = self.type_ref()
            self.expect_word("to", "For example:  dictionary of Text to Number")
            return N.TypeRef(t.line, t.col, "dictionary", self.type_ref(), key)
        if t.kind != "NAME" or t.value in KEYWORDS:
            self.error(f"I expected a type (like Number, Text or Boolean), but found {self.describe(t)}.")
        self.next()
        return N.TypeRef(t.line, t.col, t.value)

    def function(self) -> N.FuncDef:
        start = self.next()
        name = self.expect_name("a function name")
        if not self.tok.is_op("("):
            self.error("A function name needs '(' and ')' after it, even with no inputs.",
                       f"For example:  function {name.value}():")
        self.next()
        params = []
        while not self.tok.is_op(")"):
            pname = self.expect_name("an input name")
            if not self.tok.is_word("as"):
                self.error(f"Tell me what kind of value '{pname.value}' is.",
                           f"For example:  {pname.value} as Number   or   {pname.value} as Text")
            self.next()
            params.append(N.Param(pname.line, pname.col, pname.value, self.type_ref()))
            if not self.accept_op(","):
                if not self.tok.is_op(")"):
                    self.error("Separate inputs with commas.", "For example:  function add(a as Number, b as Number):")
        self.next()
        ret = None
        if self.accept_op("->") or self.accept_word("gives"):
            ret = self.type_ref()
        body = self.block("function")
        return N.FuncDef(start.line, start.col, name.value, params, ret, body)

    def structure(self) -> N.StructDef:
        start = self.next()
        name = self.expect_name("a structure name")
        self.expect_op(":")
        self.expect_newline_indent("structure")
        fields = []
        while self.tok.kind not in ("DEDENT", "EOF"):
            if self.tok.kind == "NEWLINE":
                self.next()
                continue
            fname = self.expect_name("a field name")
            if not self.tok.is_word("as"):
                self.error(f"Tell me what kind of value '{fname.value}' holds.",
                           f"For example:  {fname.value} as Number")
            self.next()
            fields.append(N.Param(fname.line, fname.col, fname.value, self.type_ref()))
            self.end_of_line()
        self.accept_dedent()
        return N.StructDef(start.line, start.col, name.value, fields)

    def enum(self) -> N.EnumDef:
        start = self.next()
        name = self.expect_name("an enum name")
        self.expect_op(":")
        self.expect_newline_indent("enum")
        variants = []
        while self.tok.kind not in ("DEDENT", "EOF"):
            if self.tok.kind == "NEWLINE":
                self.next()
                continue
            vname = self.expect_name("a variant name")
            payload = []
            if self.accept_op("("):
                while not self.tok.is_op(")"):
                    payload.append(self.type_ref())
                    if not self.accept_op(","):
                        break
                self.expect_op(")")
            variants.append(N.Variant(vname.line, vname.col, vname.value, payload))
            self.end_of_line()
        self.accept_dedent()
        return N.EnumDef(start.line, start.col, name.value, variants)

    def expect_newline_indent(self, what: str):
        if self.tok.kind != "NEWLINE":
            self.error(f"I didn't expect {self.describe(self.tok)} after the ':'.",
                       "Start the block on the next line, indented by 4 spaces.")
        self.next()
        if self.tok.kind != "INDENT":
            self.error(f"The {what} block is empty or not indented.",
                       "Put the lines that belong to it on the next lines, indented by 4 spaces.")
        self.next()

    def accept_dedent(self):
        if self.tok.kind == "DEDENT":
            self.next()

    def block(self, what: str) -> List[N.Stmt]:
        self.expect_op(":")
        self.expect_newline_indent(what)
        body = []
        while self.tok.kind not in ("DEDENT", "EOF"):
            if self.tok.kind == "NEWLINE":
                self.next()
                continue
            if self.tok.kind == "INDENT":
                self.error("This line is indented more than the lines above it.",
                           "Lines in the same block must start at the same column.")
            body.append(self.statement())
        self.accept_dedent()
        return body

    # ---------------------------------------------------------- statements
    def statement(self) -> N.Stmt:
        t = self.tok
        if t.is_op("}"):
            self.error("Fairbear doesn't use { } around blocks.",
                       "A block ends when the lines stop being indented, so this '}' can go.")
        if t.kind == "NAME":
            w = t.value
            nxt = self.peek()
            if w in FOREIGN_WORDS and not nxt.is_op("(", "=", ".", "["):
                self.error(f"Fairbear doesn't use '{w}'.", FOREIGN_WORDS[w])
            if w == "use" and nxt.kind == "STR":
                self.error("`use` lines go at the very left edge of the file, not inside a block.")
            if w == "let" or (w == "constant" and nxt.kind == "NAME"):
                return self.let_stmt()
            if w == "set":
                return self.set_stmt()
            if w == "print":
                return self.print_stmt()
            if w == "if" and nxt.is_word("it") and self.peek(2).is_word("fails"):
                self.error("`if it fails:` goes right after a `try:` block.",
                           "For example:\n    try:\n        let n = to_number(answer)\n    if it fails:\n"
                           "        print \"That wasn't a number.\"")
            if w == "if":
                return self.if_stmt()
            if w == "try" and nxt.is_op(":"):
                return self.try_stmt()
            if w == "fail" and nxt.kind not in ("NEWLINE", "EOF", "DEDENT") and not nxt.is_op("(", "=", ".", "["):
                self.next()
                val = self.expression()
                self.end_of_line()
                return N.Fail(t.line, t.col, val)
            if w == "test" and nxt.kind == "STR":
                self.error("A `test` goes at the left edge of the file, not inside a block.")
            if w == "expect" and not nxt.is_op("=") and (self.in_test or not nxt.is_op("(")):
                self.next()
                cond = self.condition()
                self.end_of_line()
                return N.Expect(t.line, t.col, cond)
            if w == "while":
                self.next()
                cond = self.condition()
                return N.While(t.line, t.col, cond, self.block("while"))
            if w == "repeat":
                return self.repeat_stmt()
            if w == "for":
                return self.for_stmt()
            if w == "match":
                return self.match_stmt()
            if w == "return":
                self.next()
                val = None
                if self.tok.kind not in ("NEWLINE", "EOF", "DEDENT"):
                    val = self.expression()
                self.end_of_line()
                return N.Return(t.line, t.col, val)
            if w == "stop":
                self.next()
                self.end_of_line()
                return N.Stop(t.line, t.col)
            if w == "skip":
                self.next()
                self.end_of_line()
                return N.Skip(t.line, t.col)
            if w == "else":
                self.error("This `else` doesn't belong to an `if`.",
                           "`else` must line up exactly with its `if` line.")
            if w in ("function", "structure", "enum", "program"):
                self.error(f"`{w}` has to be at the very left edge of the file, not inside a block.")
            if w == "when" or w == "otherwise":
                self.error(f"`{w}` can only be used inside a `match` block.")
            if w in STATEMENT_WORDS and nxt.kind not in ("NEWLINE", "EOF"):
                if w in ("add", "remove"):
                    # `add (x + 1) to list` is the statement; `add(1, 2)` calls a function
                    if not nxt.is_op("=", ".") and self.line_has_word("to" if w == "add" else "from"):
                        return self.word_stmt()
                elif not nxt.is_op("(", "=", ".", "["):
                    return self.word_stmt()
        expr = self.expression()
        if self.tok.is_op("="):
            if not isinstance(expr, (N.Name, N.Field, N.Index)):
                self.error("I can only put a value into a variable, a field or a list item.")
            self.next()
            value = self.expression()
            self.end_of_line()
            return N.Assign(t.line, t.col, expr, value)
        if not isinstance(expr, N.Call) and isinstance(expr, N.Name) and self.tok.kind == "NAME":
            self.error(f"I don't know what to do with '{expr.name}' here.",
                       "Instructions start with a word like let, set, print, if, while or a function call.",
                       tok=t)
        self.end_of_line()
        return N.ExprStmt(t.line, t.col, expr)

    def try_stmt(self) -> N.Try:
        t = self.next()
        body = self.block("try")
        while self.tok.kind == "NEWLINE":
            self.next()
        if not (self.tok.is_word("if") and self.peek().is_word("it") and self.peek(2).is_word("fails")):
            self.error("A `try:` block needs an `if it fails:` part right after it.",
                       "It says what to do when something goes wrong, for example:\n"
                       "    if it fails:\n        print \"Something went wrong: {the problem}\"", tok=t)
        self.next()
        self.next()
        self.next()
        fails = self.block("if it fails")
        return N.Try(t.line, t.col, body, fails)

    def line_has_word(self, word: str) -> bool:
        """Is `word` on the rest of this line, outside any brackets?"""
        depth = 0
        j = self.i + 1
        while j < len(self.toks):
            t = self.toks[j]
            if t.kind in ("NEWLINE", "EOF"):
                return False
            if t.is_op("(", "["):
                depth += 1
            elif t.is_op(")", "]"):
                depth -= 1
            elif depth == 0 and t.is_word(word):
                return True
            j += 1
        return False

    def let_stmt(self) -> N.Let:
        t = self.next()
        name = self.expect_name("a variable name")
        type_ref, value = None, None
        if self.accept_word("be"):
            if self.is_type_start():
                type_ref = self.type_ref()
                if self.accept_op("="):
                    value = self.expression()
            else:
                value = self.expression()
        elif self.accept_op("="):
            value = self.expression()
        elif self.tok.is_word("as"):
            self.next()
            type_ref = self.type_ref()
            if self.accept_op("="):
                value = self.expression()
        elif self.tok.is_word("to"):
            if t.value == "constant":
                self.error("Use `=` with constant.", f"For example:  constant {name.value} = 5")
            self.error("Use `be` or `=` with let.", f"For example:  let {name.value} = 5   or   let {name.value} be 5")
        else:
            self.error(f"What should '{name.value}' start as?",
                       f"For example:  let {name.value} = 0   or   let {name.value} be a Number")
        self.end_of_line()
        if t.value == "constant" and value is None:
            self.error("A constant needs a starting value.",
                       f"For example:  constant {name.value} = 3", name, "FB115")
        return N.Let(t.line, t.col, str(name.value), type_ref, value, t.value == "constant")

    def is_type_start(self) -> bool:
        t = self.tok
        if t.is_word("a", "an"):
            return True
        if t.is_word("list", "dictionary") and self.peek().is_word("of"):
            return True
        if t.kind == "NAME" and t.value[:1].isupper() and t.value not in KEYWORDS:
            nxt = self.peek()
            return nxt.is_op("=") or nxt.kind in ("NEWLINE", "EOF")
        return False

    def set_stmt(self) -> N.Assign:
        t = self.next()
        target = self.postfix()
        if not isinstance(target, (N.Name, N.Field, N.Index)):
            self.error("`set` needs a variable, a field (like player.score) or a list item (like scores[1]).", tok=t)
        if not (self.accept_word("to") or self.accept_op("=")):
            self.error("I expected `to` here.", "For example:  set score to score + 1")
        value = self.expression()
        self.end_of_line()
        return N.Assign(t.line, t.col, target, value)

    def print_stmt(self) -> N.Print:
        t = self.next()
        newline = True
        if self.tok.is_word("without") and self.peek().is_word("newline"):
            self.next()
            self.next()
            newline = False
        value = None
        if self.tok.kind not in ("NEWLINE", "EOF", "DEDENT"):
            value = self.expression()
            if self.tok.is_op(","):
                # Reuse interpolation: evaluate left to right before printing anything.
                parts = [value]
                while self.accept_op(","):
                    if self.tok.kind in ("NEWLINE", "EOF", "DEDENT"):
                        self.error("I expected another value after the comma.", "Remove the comma or add a value to print.")
                    parts.extend([" ", self.expression()])
                value = N.TextLit(t.line, t.col, parts)
        self.end_of_line()
        return N.Print(t.line, t.col, value, newline)

    def condition(self) -> N.Expr:
        cond = self.expression()
        if self.tok.is_op("="):
            self.error("A single '=' can't compare values.",
                       "To compare, use `is`, like:  if score is 10")
        return cond

    def if_stmt(self) -> N.If:
        t = self.next()
        branches = [(self.condition(), self.block("if"))]
        else_body = None
        while self.tok.is_word("else"):
            if self.peek().is_word("if"):
                self.next()
                self.next()
                branches.append((self.condition(), self.block("else if")))
            else:
                self.next()
                else_body = self.block("else")
                break
        if self.tok.is_word("elif"):
            self.error("Fairbear writes this as `else if`.")
        return N.If(t.line, t.col, branches, else_body)

    def repeat_stmt(self) -> N.Repeat:
        t = self.next()
        if self.tok.is_word("forever"):
            self.next()
            return N.Repeat(t.line, t.col, None, self.block("repeat"))
        count = self.expression()
        if not self.accept_word("times"):
            self.error("I expected `times` after the number of repeats.",
                       "For example:  repeat 3 times:")
        return N.Repeat(t.line, t.col, count, self.block("repeat"))

    def for_stmt(self) -> N.Stmt:
        t = self.next()
        if self.accept_word("each"):
            var = self.expect_name("a name for each item")
            position = self.expect_name("a name for the position").value if self.accept_word("at") else None
            if not self.accept_word("in"):
                self.error("I expected `in` here.", "For example:  for each score in scores:")
            it = self.expression()
            return N.ForEach(t.line, t.col, var.value, it, self.block("for each"), position)
        var = self.expect_name("a counter name")
        if self.tok.is_word("in"):
            self.error("Fairbear writes this loop as `for each`.",
                       f"For example:  for each {var.value} in my_list:   or count with:  for {var.value} from 1 to 10:")
        if not self.accept_word("from"):
            self.error("I expected `from` here.", f"For example:  for {var.value} from 1 to 10:")
        start = self.expression()
        down = False
        if self.tok.is_word("down") and self.peek().is_word("to"):
            self.next()
            down = True
        if not self.accept_word("to"):
            self.error("I expected `to` here.", f"For example:  for {var.value} from 1 to 10:")
        end = self.expression()
        return N.ForRange(t.line, t.col, var.value, start, end, down, self.block("for"))

    def match_stmt(self) -> N.Match:
        t = self.next()
        subject = self.expression()
        self.expect_op(":")
        self.expect_newline_indent("match")
        cases, otherwise = [], None
        while self.tok.kind not in ("DEDENT", "EOF"):
            if self.tok.kind == "NEWLINE":
                self.next()
                continue
            if self.tok.is_word("otherwise"):
                ot = self.next()
                if otherwise is not None:
                    self.error("A match can only have one `otherwise`.", tok=ot)
                otherwise = self.block("otherwise")
                continue
            if not self.tok.is_word("when"):
                self.error("Inside `match`, each case starts with `when` (or `otherwise`).",
                           "For example:  when Circle(radius):")
            if otherwise is not None:
                self.error("`otherwise` must be the last case in a match.")
            self.next()
            pat = self.pattern()
            cases.append((pat, self.block("when")))
        self.accept_dedent()
        return N.Match(t.line, t.col, subject, cases, otherwise)

    def pattern(self) -> N.Pattern:
        t = self.tok
        if t.kind in ("INT", "DEC", "STR") or t.is_op("-") or t.is_word("true", "false"):
            lit = self.unary()
            if isinstance(lit, N.TextLit) and any(not isinstance(p, str) for p in lit.parts):
                self.error("A `when` pattern can't use {braces}.", tok=t)
            return N.Pattern(t.line, t.col, "literal", literal=lit)
        name = self.expect_name("a variant name")
        enum_name = None
        if self.accept_op("."):
            enum_name = name.value
            name = self.expect_name("a variant name")
        binds = []
        if self.accept_op("("):
            while not self.tok.is_op(")"):
                binds.append(self.expect_name("a name for the value inside").value)
                if not self.accept_op(","):
                    break
            self.expect_op(")")
        return N.Pattern(t.line, t.col, "variant", name.value, enum_name, binds)

    def word_stmt(self) -> N.Stmt:
        t = self.next()
        w = t.value
        if w == "add":
            value = self.expression()
            if not self.accept_word("to"):
                self.error("I expected `to` here.", "For example:  add 5 to scores")
            target = self.target()
            self.end_of_line()
            return N.AddTo(t.line, t.col, value, target)
        if w == "remove":
            if self.tok.is_word("item") and not self.peek().is_word("from"):
                self.next()
                index = self.expression()
                self.expect_word("from", "For example:  remove item 1 from scores")
                target = self.target()
                self.end_of_line()
                return N.Remove(t.line, t.col, target, index=index)
            value = self.expression()
            self.expect_word("from", "For example:  remove \"milk\" from shopping")
            target = self.target()
            self.end_of_line()
            return N.Remove(t.line, t.col, target, value=value)
        if w in ("increase", "decrease"):
            target = self.target()
            amount: N.Expr
            if self.accept_word("by"):
                amount = self.expression()
            else:
                amount = N.IntLit(t.line, t.col, 1)
            self.end_of_line()
            op = "+" if w == "increase" else "-"
            value = N.Binary(t.line, t.col, op, target, amount, w)
            return N.Assign(t.line, t.col, target, value)
        if w in ("sort", "reverse"):
            target = self.target()
            self.end_of_line()
            return N.ListOp(t.line, t.col, w, target)
        raise AssertionError(w)

    def target(self) -> N.Expr:
        t = self.tok
        e = self.postfix()
        if not isinstance(e, (N.Name, N.Field, N.Index)):
            self.error("I expected a variable here (like scores or player.items).", tok=t)
        return e

    # --------------------------------------------------------- expressions
    def expression(self) -> N.Expr:
        return self.or_expr()

    def or_expr(self) -> N.Expr:
        left = self.and_expr()
        while self.tok.is_word("or"):
            t = self.next()
            left = N.Binary(t.line, t.col, "or", left, self.and_expr(), "or")
        return left

    def and_expr(self) -> N.Expr:
        left = self.not_expr()
        while self.tok.is_word("and"):
            t = self.next()
            left = N.Binary(t.line, t.col, "and", left, self.not_expr(), "and")
        return left

    def not_expr(self) -> N.Expr:
        if self.tok.is_word("not"):
            t = self.next()
            return N.Unary(t.line, t.col, "not", self.not_expr())
        return self.comparison()

    def comparison(self) -> N.Expr:
        left = self.additive()
        t = self.tok
        op, word, negate = self.compare_op()
        if op is None:
            return left
        right = self.additive()
        node: N.Expr = N.Binary(t.line, t.col, op, left, right, word)
        if negate:
            node = N.Unary(t.line, t.col, "not", node)
        nt = self.tok
        op2, _, _ = self.peek_compare()
        if op2:
            self.error("Compare two things at a time.",
                       "Join comparisons with `and`, like:  if age is at least 5 and age is less than 10",
                       tok=nt)
        return node

    def peek_compare(self):
        save = self.i
        try:
            return self.compare_op()
        except FairbearError:
            return None, None, None
        finally:
            self.i = save

    def compare_op(self):
        t = self.tok
        sym = {"==": "==", "!=": "!=", "<": "<", ">": ">", "<=": "<=", ">=": ">="}
        if t.kind == "OP" and t.value in sym:
            self.next()
            return sym[t.value], t.value, False
        if t.is_word("contains"):
            self.next()
            return "contains", "contains", False
        if t.is_word("has"):
            self.next()
            return "has", "has", False
        if not t.is_word("is"):
            return None, None, False
        self.next()
        negate = False
        if self.accept_word("not"):
            negate = True
        if self.tok.is_word("equal") and self.peek().is_word("to"):
            self.next()
            self.next()
            return ("!=" if negate else "=="), "is equal to", False
        if self.tok.is_word("less", "greater") and self.peek().is_word("than"):
            which = self.next().value
            self.next()
            if self.tok.is_word("or") and self.peek().is_word("equal") and self.peek(2).is_word("to"):
                self.next()
                self.next()
                self.next()
                op = "<=" if which == "less" else ">="
                word = f"is {which} than or equal to"
            else:
                op = "<" if which == "less" else ">"
                word = f"is {which} than"
            return op, word, negate
        if self.tok.is_word("at") and self.peek().is_word("least", "most"):
            self.next()
            which = self.next().value
            return (">=" if which == "least" else "<="), f"is at {which}", negate
        if self.tok.is_word("more", "bigger", "smaller", "fewer") and self.peek().is_word("than"):
            w = self.next().value
            self.next()
            return (">" if w in ("more", "bigger") else "<"), f"is {w} than", negate
        return ("!=" if negate else "=="), ("is not" if negate else "is"), False

    def additive(self) -> N.Expr:
        left = self.multiplicative()
        while True:
            t = self.tok
            if t.is_op("+") or t.is_word("plus"):
                op = "+"
            elif t.is_op("-") or t.is_word("minus"):
                op = "-"
            else:
                return left
            self.next()
            left = N.Binary(t.line, t.col, op, left, self.multiplicative(), str(t.value))

    def multiplicative(self) -> N.Expr:
        left = self.unary()
        while True:
            t = self.tok
            if t.is_op("*") or t.is_word("times"):
                # `repeat 3 times:` -> 'times' ends the expression
                nxt = self.peek()
                if t.is_word("times") and (nxt.is_op(":") or nxt.kind in ("NEWLINE", "EOF")):
                    return left
                op = "*"
            elif t.is_op("/"):
                op = "/"
            elif t.is_word("divided") and self.peek().is_word("by"):
                self.next()
                op = "/"
            elif t.is_word("mod") or t.is_op("%"):
                op = "mod"
            else:
                return left
            self.next()
            word = {"*": "times", "/": "divided by", "mod": "mod"}[op]
            left = N.Binary(t.line, t.col, op, left, self.unary(), word)

    def unary(self) -> N.Expr:
        t = self.tok
        if t.is_op("-") or t.is_word("minus"):
            self.next()
            operand = self.unary()
            if isinstance(operand, N.IntLit):
                return N.IntLit(t.line, t.col, -operand.value)
            if isinstance(operand, N.DecLit):
                return N.DecLit(t.line, t.col, -operand.value)
            return N.Unary(t.line, t.col, "neg", operand)
        return self.postfix()

    def postfix(self) -> N.Expr:
        e = self.primary()
        while True:
            t = self.tok
            if t.is_op("("):
                if not isinstance(e, (N.Name, N.Field)):
                    self.error("Only functions can be called with ( ).")
                self.next()
                args, labels = [], []
                while not self.tok.is_op(")"):
                    named = self.tok.kind == "NAME" and self.peek().is_op(":")
                    if args and named != bool(labels):
                        self.error("Please name every value or leave all the names out.",
                                   'For example: Pet(name: "Rex", age: 3)')
                    if named:
                        label = self.next()
                        self.next()  # colon
                        labels.append(N.Name(label.line, label.col, label.value))
                    args.append(self.expression())
                    if not self.accept_op(","):
                        if not self.tok.is_op(")"):
                            self.error(f"I expected ',' or ')' but found {self.describe(self.tok)}.",
                                       "Separate the values you pass in with commas.")
                self.next()
                e = N.Call(e.line, e.col, e, args, labels)
            elif t.is_op("."):
                self.next()
                name = self.tok
                if name.kind != "NAME":
                    self.error("I expected a field name after the dot.", "For example:  player.score")
                self.next()
                e = N.Field(name.line, name.col, e, name.value)
            elif t.is_op("["):
                self.next()
                idx = self.expression()
                self.expect_op("]")
                e = N.Index(t.line, t.col, e, idx)
            else:
                return e

    def primary(self) -> N.Expr:
        t = self.tok
        if t.kind == "INT":
            self.next()
            return N.IntLit(t.line, t.col, t.value)
        if t.kind == "DEC":
            self.next()
            return N.DecLit(t.line, t.col, t.value)
        if t.kind == "STR":
            self.next()
            parts: List = []
            for p in t.value:
                if isinstance(p, str):
                    parts.append(p)
                else:
                    sub = Parser(p)
                    e = sub.expression()
                    if sub.tok.kind != "EOF":
                        sub.error(f"I didn't expect {sub.describe(sub.tok)} inside the braces.")
                    parts.append(e)
            return N.TextLit(t.line, t.col, parts)
        if t.is_op("("):
            self.next()
            e = self.expression()
            self.expect_op(")")
            return e
        if t.is_op("["):
            self.next()
            items = []
            while not self.tok.is_op("]"):
                items.append(self.expression())
                if not self.accept_op(","):
                    if not self.tok.is_op("]"):
                        self.error(f"I expected ',' or ']' but found {self.describe(self.tok)}.",
                                   "Separate list items with commas, like [1, 2, 3]")
            self.next()
            return N.ListLit(t.line, t.col, items)
        if t.is_op("{"):
            self.next()
            keys, values = [], []
            while not self.tok.is_op("}"):
                keys.append(self.expression())
                if not self.tok.is_op(":"):
                    self.error(f"I expected ':' after this key, but found {self.describe(self.tok)}.",
                               'A dictionary pairs each key with a value, like {"Ann": 9, "Bo": 11}')
                self.next()
                values.append(self.expression())
                if not self.accept_op(","):
                    if not self.tok.is_op("}"):
                        self.error(f"I expected ',' or '}}' but found {self.describe(self.tok)}.",
                                   'Separate the pairs with commas, like {"Ann": 9, "Bo": 11}')
            self.next()
            return N.DictLit(t.line, t.col, keys, values)
        if t.kind == "NAME":
            w = t.value
            if w in ("true", "false"):
                self.next()
                return N.BoolLit(t.line, t.col, w == "true")
            if w == "length" and self.peek().is_word("of"):
                self.next()
                self.next()
                return N.Length(t.line, t.col, self.postfix())
            if w == "ask":
                self.next()
                kind = "text"
                if self.tok.is_word("number", "decimal") and not self.peek().is_op(".", "[", "("):
                    kind = self.next().value
                prompt = None
                nt = self.tok
                if nt.kind in ("STR", "INT", "DEC") or nt.is_op("(", "[") or \
                        (nt.kind == "NAME" and (nt.value not in KEYWORDS or nt.value in ("true", "false"))):
                    prompt = self.postfix()
                return N.Ask(t.line, t.col, kind, prompt)
            if w == "the" and self.peek().is_word("problem"):
                self.next()
                self.next()
                return N.Problem(t.line, t.col)
            if w == "random" and self.peek().is_word("number") and self.peek(2).is_word("from"):
                self.next()
                self.next()
                self.next()
                low = self.additive()
                self.expect_word("to", "For example:  random number from 1 to 6")
                high = self.additive()
                return N.Random(t.line, t.col, low, high)
            if w in KEYWORDS:
                self.error(f"I didn't expect the word '{w}' here.", self.keyword_hint(w))
            self.next()
            return N.Name(t.line, t.col, w)
        if t.kind in ("NEWLINE", "EOF"):
            self.error("This line ends too early. I expected a value here.")
        if t.is_op("="):
            self.error("I didn't expect '=' here.", "To compare values use `is`, like:  if x is 5")
        self.error(f"I expected a value here, but found {self.describe(t)}.")

    def keyword_hint(self, w: str) -> Optional[str]:
        if w in ("plus", "minus", "times", "divided", "and", "or", "is", "mod"):
            return f"'{w}' needs a value on both sides, like:  a {w} b"
        if w == "be":
            return "Use `be` right after `let`, like:  let x be 5"
        return None


def parse(src: str, file_index: int = 0) -> N.Program:
    return Parser(tokenize(src, file_index)).parse_program()
