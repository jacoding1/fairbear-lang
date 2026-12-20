"""# Formatting Fairbear code

Run `fairbear fmt main.farrin` to tidy one file in place. Give several files
or folders together, or run `fairbear fmt` to start in the current folder.
Folder searches include nested `.farrin` files but skip dot entries and links.

Use `fairbear fmt --check` to list files that would change without writing.
It returns 1 if any file needs formatting. Both modes return 1 on errors
and 0 on success. Other valid files are still processed after an error.

For example, `let  scores=[1,2+3]` becomes `let scores = [1, 2 + 3]`.
Blocks and bracket continuations use four spaces per level. The formatter
keeps comments, literal spelling (including interpolations), UTF-8 BOM and
CRLF style. It parses each file and compares tokens before replacing it.
Use `fairbear check` separately to check types and imports.
"""
import os
from pathlib import Path
import stat
import sys
import tempfile

from .diagnostics import FairbearError, format_error
from .lexer import KEYWORDS, tokenize
from .parser import Parser


# Keywords introducing expressions take a space before a list or group, unlike
# a function name or a value being indexed. True and false are values too.
_PREFIX = (KEYWORDS - {"true", "false"}) | {
    "expect", "fail", "has", "than", "equal",
}


def _value(token):
    if token.kind == "NAME":
        return token.value not in _PREFIX
    return token.kind in ("INT", "DEC", "STR") or token.is_op(")", "]", "}")


def _layout(lines, tokens):
    rows = [[] for _ in lines]
    # Ignore synthetic dedents at EOF, which can land on a final comment.
    last = max((i for i, t in enumerate(tokens) if t.kind == "NEWLINE"), default=-1)
    soft_commands = set()
    cursor = Parser(tokens)
    for i, token in enumerate(tokens[:last + 1]):
        if token.kind != "NEWLINE":
            rows[token.line - 1].append(token)
        first = not i or tokens[i - 1].kind in ("NEWLINE", "INDENT", "DEDENT")
        if first and token.is_word("add", "remove"):
            cursor.i = i
            if cursor.line_has_word("to" if token.value == "add" else "from"):
                soft_commands.add(token.line)

    output = []
    widths = [0]
    depth = 0
    for line, row in zip(lines, rows):
        parts = []
        previous = None
        after_value = False
        unary = False
        end = 0
        for token in row:
            if token.kind == "INDENT":
                widths.append(token.value)
                continue
            if token.kind == "DEDENT":
                widths.pop()
                continue
            if token.is_op(")", "]", "}"):
                depth -= 1
            if previous is None:
                parts.append("    " * (len(widths) - 1 + depth))
            elif not (unary or previous.is_op("(", "[", "{", ".")
                      or token.is_op(")", "]", "}", ",", ":", ".")
                      or (token.is_op("(", "[") and after_value)):
                parts.append(" ")
            start = token.col - 1
            end = start + token.length
            parts.append(line[start:end])
            unary = token.is_op("-") and not after_value
            after_value = _value(token) and not (previous is None and token.line in soft_commands)
            previous = token
            if token.is_op("(", "[", "{"):
                depth += 1

        comment = line[end:].strip(" \t")
        if comment:
            if parts:
                parts.append("  ")
            else:
                # Comments do not emit INDENT. They may precede a block's
                # first statement or already be outside a finished block.
                width = len(line[:line.index("#")].expandtabs(4))
                level = len(widths) - 1
                if not depth:
                    level = sum(w <= width for w in widths[1:]) + (width > widths[-1])
                parts.append("    " * (level + depth))
            parts.append(comment)
        output.append("".join(parts))
    return "\n".join(output).rstrip("\n") + ("\n" if any(output) else "")


def _validated(source):
    lines = source.split("\n")
    tokens = tokenize(source)
    Parser(tokens).parse_program()
    # Compare exact spellings (including entire interpolated strings) plus
    # logical line breaks and block structure, not columns or indent widths.
    signature = []
    for token in tokens:
        text = ""
        if token.kind not in ("NEWLINE", "INDENT", "DEDENT", "EOF"):
            start = token.col - 1
            text = lines[token.line - 1][start:start + token.length]
        signature.append((token.kind, text))
    return lines, tokens, signature


def format_source(source: str) -> str:
    bom = "\ufeff" if source.startswith("\ufeff") else ""
    newline = "\r\n" if "\r\n" in source else "\n"
    source = source[len(bom):].replace("\r\n", "\n").replace("\r", "\n")
    lines, tokens, before = _validated(source)
    result = _layout(lines, tokens)
    if result != source and _validated(result)[2] != before:
        raise ValueError("Formatting would change this program; leaving it alone.")
    return bom + result.replace("\n", newline)


def _linked(path):
    # Windows junctions are not symlinks. lstat also exposes them before Python 3.12.
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _sources(path):
    if _linked(path):
        raise ValueError("Please give the original file or folder, not a link.")
    if path.is_dir():
        for child in sorted(path.iterdir()):
            if child.name.startswith(".") or _linked(child):
                continue
            if child.is_dir() or child.suffix == ".farrin":
                yield from _sources(child)
    elif path.is_file() and path.suffix == ".farrin":
        yield path
    else:
        raise ValueError("Expected an existing .farrin file or folder.")


def _replace(path, original, result):
    # Keep the original intact on write failures and avoid clobbering edits.
    mode = stat.S_IMODE(path.stat().st_mode)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(result)
        os.chmod(temp.name, mode)
        if _linked(path) or path.read_bytes() != original:
            raise ValueError("The file changed during formatting. Please try again.")
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def cmd_fmt(args) -> int:
    status = 0
    files = {}  # type: dict[Path, Path]
    for name in args.files or ["."]:
        try:
            for path in _sources(Path(name)):
                files.setdefault(path.resolve(), path)
        except (OSError, ValueError, RecursionError) as error:
            print(f"{name}: {error}", file=sys.stderr)
            status = 1

    for path in files.values():
        try:
            original = path.read_bytes()
            source = original.decode("utf-8")
            result = format_source(source).encode("utf-8")
            if original == result:
                continue
            if args.check:
                print(f"Would format {path}")
                status = 1
            else:
                _replace(path, original, result)
                print(f"Formatted {path}")
        except FairbearError as error:
            expert = getattr(args, "expert", False)
            print(format_error(error, str(path), source, expert), file=sys.stderr)
            status = 1
        except (OSError, ValueError, RecursionError) as error:
            print(f"{path}: {error}", file=sys.stderr)
            status = 1
    return status
