"""Turns Fairbear source text into tokens.

Indentation is meaningful (like Python): the lexer emits INDENT / DEDENT
tokens. Tabs count as moving to the next multiple of 4 columns, so files
written in any editor on Windows, macOS or Linux behave the same.
Newlines inside ( ) or [ ] are ignored, so long lists can span lines.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Union

from .diagnostics import FairbearError

# Words that can never be used as variable names.
KEYWORDS = {
    "let", "set", "be", "to", "if", "else", "while", "for", "each", "in",
    "repeat", "function", "program", "return", "print", "structure", "enum",
    "match", "when", "otherwise", "and", "or", "not", "is", "true", "false",
    "plus", "minus", "times", "divided", "by", "mod", "stop", "skip", "of",
    "as", "from", "ask", "use",
}

OPERATORS = ["->", "<=", ">=", "==", "!=", "(", ")", "[", "]", ",", ".", ":",
             "+", "-", "*", "/", "<", ">", "=", "%"]

SMART_QUOTES = {"\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'"}


@dataclass
class Token:
    kind: str          # NAME INT DEC STR OP NEWLINE INDENT DEDENT EOF
    value: object
    line: int
    col: int
    length: int = 1

    def is_op(self, *ops: str) -> bool:
        return self.kind == "OP" and self.value in ops

    def is_word(self, *words: str) -> bool:
        return self.kind == "NAME" and self.value in words

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Token({self.kind},{self.value!r},{self.line}:{self.col})"


# A string literal is a list of parts: plain text or a list of tokens
# (an interpolated expression like {name}).
StrPart = Union[str, List[Token]]


class Lexer:
    def __init__(self, src: str, line: int = 1, col: int = 1, inline: bool = False):
        self.src = src
        self.pos = 0
        self.line = line
        self.col = col
        self.inline = inline        # True for {expressions} inside strings
        self.tokens: List[Token] = []
        self.indents = [0]
        self.depth = 0              # bracket depth

    # -- helpers ---------------------------------------------------------
    def error(self, msg: str, hint: str = None, length: int = 1, line=None, col=None):
        raise FairbearError("FB001", msg, line or self.line, col or self.col, length, hint)

    def peek(self, off: int = 0) -> str:
        p = self.pos + off
        return self.src[p] if p < len(self.src) else ""

    def advance(self, n: int = 1) -> str:
        s = self.src[self.pos:self.pos + n]
        for ch in s:
            if ch == "\n":
                self.line += 1
                self.col = 1
            else:
                self.col += 1
        self.pos += n
        return s

    def add(self, kind, value, line, col, length=1):
        self.tokens.append(Token(kind, value, line, col, length))

    # -- main loop ---------------------------------------------------------
    def tokenize(self) -> List[Token]:
        at_line_start = not self.inline
        while self.pos < len(self.src):
            if at_line_start and self.depth == 0:
                if self.handle_indentation():
                    continue          # blank/comment line: next line is a fresh start
                at_line_start = False
            ch = self.peek()
            if ch == "\n":
                if self.depth == 0 and not self.inline:
                    if self.tokens and self.tokens[-1].kind not in ("NEWLINE", "INDENT", "DEDENT"):
                        self.add("NEWLINE", "\n", self.line, self.col)
                    self.advance()
                    at_line_start = True
                else:
                    self.advance()
                continue
            if ch in " \t":
                self.advance()
                continue
            if ch == "#":
                while self.pos < len(self.src) and self.peek() != "\n":
                    self.advance()
                continue
            if ch.isdigit():
                self.number()
                continue
            if ch.isalpha() or ch == "_":
                self.name()
                continue
            if ch in "\"'":
                self.string(ch)
                continue
            if ch in SMART_QUOTES:
                self.error("This is a curly quote mark, which Fairbear can't read.",
                           f"Use a straight quote {SMART_QUOTES[ch]} instead. Curly quotes often "
                           "sneak in when code is copied from a word processor.")
            matched = False
            for op in OPERATORS:
                if self.src.startswith(op, self.pos):
                    line, col = self.line, self.col
                    self.advance(len(op))
                    if op in "([":
                        self.depth += 1
                    elif op in ")]":
                        self.depth = max(0, self.depth - 1)
                    self.add("OP", op, line, col, len(op))
                    matched = True
                    break
            if matched:
                continue
            if ch in "{}":
                self.error(f"A '{ch}' can only be used inside text, like \"Hello {{name}}\".")
            if ch == ";":
                self.error("Fairbear doesn't need semicolons.",
                           "Just put each instruction on its own line.")
            self.error(f"I don't understand the character '{ch}'.")

        if not self.inline:
            if self.tokens and self.tokens[-1].kind not in ("NEWLINE", "DEDENT", "INDENT"):
                self.add("NEWLINE", "\n", self.line, self.col)
            while len(self.indents) > 1:
                self.indents.pop()
                self.add("DEDENT", None, self.line, 1)
        self.add("EOF", None, self.line, self.col)
        return self.tokens

    def handle_indentation(self) -> bool:
        """Measure leading whitespace. Returns True if the line was blank/comment."""
        width = 0
        start = self.pos
        while self.pos < len(self.src) and self.peek() in " \t":
            if self.peek() == "\t":
                width = (width // 4 + 1) * 4
            else:
                width += 1
            self.advance()
        ch = self.peek()
        if ch in ("\n", "#", ""):
            # blank or comment-only line: indentation doesn't matter
            while self.pos < len(self.src) and self.peek() != "\n":
                self.advance()
            if self.peek() == "\n":
                self.advance()
            return True
        _ = start
        if width > self.indents[-1]:
            self.indents.append(width)
            self.add("INDENT", width, self.line, 1)
        elif width < self.indents[-1]:
            while width < self.indents[-1]:
                self.indents.pop()
                self.add("DEDENT", width, self.line, 1)
            if width != self.indents[-1]:
                self.error("This line's indentation doesn't line up with any block above it.",
                           "Indent with 4 spaces per level, and make lines in the same "
                           "block start at the same column.", line=self.line, col=1)
        return False

    def number(self):
        line, col, start = self.line, self.col, self.pos
        while self.peek().isdigit() or (self.peek() == "_" and self.peek(1).isdigit()):
            self.advance()
        is_dec = False
        if self.peek() == "." and self.peek(1).isdigit():
            is_dec = True
            self.advance()
            while self.peek().isdigit() or (self.peek() == "_" and self.peek(1).isdigit()):
                self.advance()
        text = self.src[start:self.pos].replace("_", "")
        if self.peek().isalpha():
            self.error("A number can't have letters stuck to it.",
                       "Names have to start with a letter, like 'player1'.", line=line, col=col)
        if is_dec:
            self.add("DEC", float(text), line, col, self.pos - start)
        else:
            value = int(text)
            if value > 2**63 - 1:
                self.error("This number is too big. Whole numbers go up to 9223372036854775807.",
                           "For bigger values use a Decimal, like 1.0e20 -> write 100000000000000000000.0",
                           line=line, col=col, length=self.pos - start)
            self.add("INT", value, line, col, self.pos - start)

    def name(self):
        line, col, start = self.line, self.col, self.pos
        while self.peek().isalnum() or self.peek() == "_":
            self.advance()
        word = self.src[start:self.pos]
        self.add("NAME", word, line, col, len(word))

    def string(self, quote: str):
        line, col = self.line, self.col
        self.advance()
        parts: List[StrPart] = []
        buf = []
        while True:
            ch = self.peek()
            if ch == "" or ch == "\n":
                self.error("This text is missing its closing quote.",
                           f"Put a {quote} at the end of the text.", line=line, col=col)
            if ch == quote:
                self.advance()
                break
            if ch == "\\":
                nxt = self.peek(1)
                mapping = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'",
                           "{": "{", "}": "}"}
                if nxt in mapping:
                    buf.append(mapping[nxt])
                    self.advance(2)
                    continue
                self.error(f"I don't know the escape '\\{nxt}'.",
                           "Known escapes: \\n (new line), \\t (tab), \\\\ \\\" \\' \\{ \\}")
            if ch == "{":
                if self.peek(1) == "{":
                    buf.append("{")
                    self.advance(2)
                    continue
                if buf:
                    parts.append("".join(buf))
                    buf = []
                parts.append(self.interpolation())
                continue
            if ch == "}":
                if self.peek(1) == "}":
                    buf.append("}")
                    self.advance(2)
                    continue
                self.error("A lone '}' in text. Did you forget the opening '{'?",
                           "To show a real brace, write }} (or {{ for an opening one).")
            buf.append(ch)
            self.advance()
        if buf or not parts:
            parts.append("".join(buf))
        self.add("STR", parts, line, col, self.col - col if self.line == line else 1)

    def interpolation(self) -> List[Token]:
        line, col = self.line, self.col
        self.advance()  # {
        start = self.pos
        depth = 0
        in_str = None
        while True:
            ch = self.peek()
            if ch == "" or ch == "\n":
                self.error("This '{' inside text is never closed with '}'.", line=line, col=col)
            if in_str:
                if ch == "\\":
                    self.advance(2)
                    continue
                if ch == in_str:
                    in_str = None
            elif ch in "\"'":
                in_str = ch
            elif ch in "([":
                depth += 1
            elif ch in ")]":
                depth -= 1
            elif ch == "}" and depth <= 0:
                break
            self.advance()
        inner = self.src[start:self.pos]
        inner_line, inner_col = line, col + 1
        self.advance()  # }
        if not inner.strip():
            raise FairbearError("FB002", "Empty {} inside text.", line, col, 2,
                                "Put a value between the braces, like \"Score: {score}\".")
        sub = Lexer(inner, inner_line, inner_col, inline=True)
        return sub.tokenize()


def tokenize(src: str, file_index: int = 0) -> List[Token]:
    if src.startswith("\ufeff"):
        src = src[1:]
    src = src.replace("\r\n", "\n").replace("\r", "\n")
    return Lexer(src, line=1 + (file_index << 20)).tokenize()
