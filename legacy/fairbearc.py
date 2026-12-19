#!/usr/bin/env python3
import sys, re, os
from dataclasses import dataclass
from typing import List, Optional, Union

# ---------- Lexer ----------

TOKEN_SPEC = [
    ("NEWLINE",    r"\n"),
    ("WS",         r"[ \t]+"),
    ("COMMENT",    r"\#.*"),
    ("STRING",     r"\"([^\"\\]|\\.)*\"|'([^'\\]|\\.)*'"),
    ("NUMBER",     r"\d+\.\d+|\d+"),
    ("DOT",        r"\."),
    ("COLON",      r":"),
    ("COMMA",      r","),
    ("LPAREN",     r"\("),
    ("RPAREN",     r"\)"),
    ("LBRACKET",   r"\["),
    ("RBRACKET",   r"\]"),
    ("ARROW",      r"->"),
    ("IDENT",      r"[A-Za-z_]\w*"),
    ("OTHER",      r"."),  # catch-all for error reporting
]

TOKEN_RE = re.compile("|".join(f"(?P<{name}>{pat})" for name, pat in TOKEN_SPEC))

KEYWORDS = {
    "function","program","let","be","as","return","if","else","while",
    "label","go","to","print","without","newline","set","true","false",
    "structure","enum","match","when","otherwise","list","of","length","add","not",
    "for","each","in","plus","minus","times","divided","is","less","than",
    "greater","equal","and","or",
}

@dataclass
class Tok:
    kind: str
    text: str
    line: int
    col: int
    indent: int  # indentation level in spaces (multiple of 4), tracked on NEWLINE

def lex(src: str) -> List[Tok]:
    toks: List[Tok] = []
    line = 1
    col_base = 1
    i = 0
    indent_current = 0
    bol = True  # beginning of line

    while i < len(src):
        m = TOKEN_RE.match(src, i)
        if not m:
            raise SystemExit(f"Lex error at line {line}")
        kind = m.lastgroup
        text = m.group()
        if kind == "NEWLINE":
            toks.append(Tok("NEWLINE", text, line, col_base, indent_current))
            line += 1
            col_base = 1
            bol = True
            indent_current = 0
        elif kind == "WS":
            if bol:
                indent_current += len(text.replace("\t","    "))
            else:
                # normal whitespace inside line -> ignored
                pass
            col_base += len(text)
        elif kind == "COMMENT":
            # skip to end of line
            col_base += len(text)
        else:
            bol = False
            if kind == "IDENT" and text in KEYWORDS:
                kind = text.upper()
            toks.append(Tok(kind, text, line, col_base, indent_current))
            col_base += len(text)
        i = m.end()

    toks.append(Tok("EOF","", line, col_base, indent_current))
    return toks

# ---------- AST ----------
@dataclass
class Node: ...
@dataclass
class Program(Node):
    body: List[Node]

@dataclass
class FuncDef(Node):
    name: str
    params: List[tuple]  # (name, type)
    ret_type: str
    body: List[Node]

@dataclass
class Let(Node):
    name: str
    typ: str
    expr: Optional[str]  # keep as source expr for now

@dataclass
class Assign(Node):
    name: str
    expr: str

@dataclass
class FieldAssign(Node):
    struct_name: str
    field_name: str
    expr: str

@dataclass
class If(Node):
    cond: str
    then_body: List[Node]
    elifs: List[tuple]  # list of (cond, body)
    else_body: Optional[List[Node]]

@dataclass
class While(Node):
    cond: str
    body: List[Node]

@dataclass
class Label(Node):
    name: str

@dataclass
class Goto(Node):
    name: str

@dataclass
class Print(Node):
    expr: str
    newline: bool  # True=print with newline

@dataclass
class Return(Node):
    expr: str

@dataclass
class StructDef(Node):
    name: str
    fields: List[tuple]  # (field_name, field_type)

@dataclass
class EnumDef(Node):
    name: str
    variants: List[tuple]  # (variant_name, optional_payload_type)

@dataclass
class Match(Node):
    expr: str
    cases: List[tuple]  # (pattern, body)
    otherwise_case: Optional[List[Node]]

@dataclass
class ArrayIndexAssign(Node):
    array_name: str
    index: str
    expr: str

@dataclass
class ArrayAdd(Node):
    expr: str
    array_name: str

@dataclass
class ForEach(Node):
    var_name: str
    array_name: str
    body: List[Node]

# ---------- Parser (indent-based) ----------
class Parser:
    def __init__(self, toks: List[Tok]):
        self.toks = toks
        self.i = 0

    def cur(self) -> Tok:
        return self.toks[self.i]

    def eat(self, kind=None) -> Tok:
        t = self.cur()
        if kind and t.kind != kind:
            self.error(f"Expected {kind}, found {t.kind}")
        self.i += 1
        return t

    def error(self, msg):
        t = self.cur()
        pointer = f"Line {t.line}, col {t.col}: {msg}"
        raise SystemExit(pointer)

    def expect_newline(self):
        if self.cur().kind == "NEWLINE":
            self.eat()
        # allow optional trailing NEWLINEs

    def parse(self) -> Program:
        # top-level: zero or more statements; 'program:' creates a main body
        body: List[Node] = []
        while self.cur().kind != "EOF":
            if self.cur().kind == "NEWLINE":
                self.eat()
                continue
            node, _ = self.parse_stmt(0)
            body.append(node)
        return Program(body)

    def parse_block(self, base_indent: int) -> List[Node]:
        body: List[Node] = []
        while True:
            t = self.cur()
            if t.kind in ("EOF",):
                break
            if t.kind == "NEWLINE":
                self.eat()
                continue
            if t.indent < base_indent:
                break
            if t.indent != base_indent:
                self.error("Indentation must be multiples of 4 and consistent")
            node, _ = self.parse_stmt(base_indent)
            body.append(node)
        return body

    def parse_stmt(self, base_indent: int):
        t = self.cur()
        # Function
        if t.kind == "FUNCTION":
            self.eat()
            # Allow keywords as function names
            name_tok = self.cur()
            if name_tok.kind == "IDENT" or name_tok.text in KEYWORDS:
                name = self.eat().text
            else:
                self.error(f"Expected function name, found {name_tok.kind}")
            self.eat("LPAREN")
            params = []
            if self.cur().kind != "RPAREN":
                while True:
                    pname = self.eat("IDENT").text
                    self.eat("AS")
                    ptype = self.eat("IDENT").text
                    params.append((pname, ptype))
                    if self.cur().kind == "COMMA":
                        self.eat()
                        continue
                    break
            self.eat("RPAREN")
            self.eat("ARROW")
            ret_type = self.eat("IDENT").text
            self.eat("COLON")
            self.expect_newline()
            body = self.parse_block(base_indent+4)
            return FuncDef(name, params, ret_type, body), base_indent

        # program:
        if t.kind == "PROGRAM":
            self.eat()
            self.eat("COLON")
            self.expect_newline()
            body = self.parse_block(base_indent+4)
            # Transform into a synthetic FuncDef main
            fd = FuncDef("main", [], "int", body)
            return fd, base_indent

        # label
        if t.kind == "LABEL":
            self.eat()
            name = self.eat("IDENT").text
            self.eat("COLON")
            self.expect_newline()
            return Label(name), base_indent

        # goto
        if t.kind == "GO":
            self.eat()
            self.eat("TO")
            name = self.eat("IDENT").text
            self.expect_newline()
            return Goto(name), base_indent

        # let declaration
        if t.kind == "LET":
            self.eat()
            name = self.eat("IDENT").text
            self.eat("BE")
            # optional 'a' or 'an' as plain identifiers (grammar sugar)
            if self.cur().kind == "IDENT" and self.cur().text.lower() in ("a","an"):
                self.eat()
            
            # Check for array type: "list of Type"
            if self.cur().kind == "LIST":
                self.eat("LIST")
                self.eat("OF")
                element_type = self.eat("IDENT").text
                typ = f"list_of_{element_type}"
            else:
                typ = self.eat("IDENT").text
            
            # collect remainder of line for "= expr"
            tail = []
            while self.cur().kind not in ("NEWLINE","EOF"):
                tail.append(self.eat().text)
            self.expect_newline()
            expr = None
            if tail:
                s = " ".join(tail).strip()
                if s.startswith("="):
                    s = s[1:].strip()
                expr = s if s else None
            return Let(name, typ, expr), base_indent

        # set assignment
        if t.kind == "SET":
            self.eat()
            name = self.eat("IDENT").text
            
            # Check for array index assignment (set array[index] to value)
            index = None
            if self.cur().kind == "LBRACKET":
                self.eat("LBRACKET")
                index_parts = []
                while self.cur().kind != "RBRACKET":
                    index_parts.append(self.eat().text)
                self.eat("RBRACKET")
                index = " ".join(index_parts).strip()
            
            # Check for field assignment (set struct.field to value)
            field_name = None
            if self.cur().kind == "DOT":
                self.eat("DOT")
                field_name = self.eat("IDENT").text
            
            self.eat("TO")
            # collect until newline
            parts = []
            while self.cur().kind not in ("NEWLINE","EOF"):
                parts.append(self.eat().text)
            self.expect_newline()
            
            if index:
                # Array index assignment: set array[index] to value
                return ArrayIndexAssign(name, index, " ".join(parts).strip()), base_indent
            elif field_name:
                # Field assignment: set struct.field to value
                return FieldAssign(name, field_name, " ".join(parts).strip()), base_indent
            else:
                # Regular assignment: set variable to value
                return Assign(name, " ".join(parts).strip()), base_indent

        # if / elif / else
        if t.kind == "IF":
            self.eat()
            cond = self.collect_until_colon().strip()
            self.eat("COLON")
            self.expect_newline()
            then_body = self.parse_block(base_indent+4)
            elifs = []
            else_body = None
            while True:
                # lookahead for else/elif at same indent
                t2 = self.cur()
                if t2.kind in ("EOF","NEWLINE") or t2.indent != base_indent:
                    break
                if t2.kind == "ELSE":
                    self.eat()
                    if self.cur().kind == "IF":
                        # elif
                        self.eat()
                        ec = self.collect_until_colon().strip()
                        self.eat("COLON")
                        self.expect_newline()
                        eb = self.parse_block(base_indent+4)
                        elifs.append((ec, eb))
                        continue
                    else:
                        # else:
                        self.eat("COLON")
                        self.expect_newline()
                        else_body = self.parse_block(base_indent+4)
                        break
                else:
                    break
            return If(cond, then_body, elifs, else_body), base_indent

        # while
        if t.kind == "WHILE":
            self.eat()
            cond = self.collect_until_colon().strip()
            self.eat("COLON")
            self.expect_newline()
            body = self.parse_block(base_indent+4)
            return While(cond, body), base_indent

        # print / print without newline
        if t.kind == "PRINT":
            self.eat()
            newline = True  # Default to newline
            if self.cur().kind == "WITHOUT":
                self.eat()
                self.eat("NEWLINE")
                newline = False
            # collect rest of line
            parts = []
            while self.cur().kind not in ("NEWLINE","EOF"):
                parts.append(self.eat().text)
            self.expect_newline()
            expr = " ".join(parts).strip()
            return Print(expr, newline), base_indent

        # return
        if t.kind == "RETURN":
            self.eat()
            parts = []
            while self.cur().kind not in ("NEWLINE","EOF"):
                parts.append(self.eat().text)
            self.expect_newline()
            return Return(" ".join(parts).strip()), base_indent

        # structure definition
        if t.kind == "STRUCTURE":
            self.eat()
            name = self.eat("IDENT").text
            self.eat("COLON")
            self.expect_newline()
            
            # Parse fields
            fields = []
            while True:
                t2 = self.cur()
                if t2.kind in ("EOF","NEWLINE") or t2.indent <= base_indent:
                    break
                if t2.indent != base_indent + 4:
                    self.error("Structure field indentation must be 4 spaces")
                
                field_name = self.eat("IDENT").text
                self.eat("AS")
                field_type = self.eat("IDENT").text
                fields.append((field_name, field_type))
                self.expect_newline()
            
            return StructDef(name, fields), base_indent

        # enum definition
        if t.kind == "ENUM":
            self.eat()
            name = self.eat("IDENT").text
            self.eat("COLON")
            self.expect_newline()
            
            # Parse variants
            variants = []
            while True:
                t2 = self.cur()
                if t2.kind in ("EOF","NEWLINE") or t2.indent <= base_indent:
                    break
                if t2.indent != base_indent + 4:
                    self.error("Enum variant indentation must be 4 spaces")
                
                variant_name = self.eat("IDENT").text
                
                # Check for payload type
                payload_type = None
                if self.cur().kind == "LPAREN":
                    self.eat("LPAREN")
                    payload_type = self.eat("IDENT").text
                    self.eat("RPAREN")
                
                variants.append((variant_name, payload_type))
                self.expect_newline()
            
            return EnumDef(name, variants), base_indent

        # match expression
        if t.kind == "MATCH":
            self.eat()
            expr = self.collect_until_colon().strip()
            self.eat("COLON")
            self.expect_newline()
            
            # Parse cases
            cases = []
            otherwise_case = None
            
            while True:
                t2 = self.cur()
                if t2.kind in ("EOF","NEWLINE") or t2.indent <= base_indent:
                    break
                if t2.indent != base_indent + 4:
                    self.error("Match case indentation must be 4 spaces")
                
                if t2.kind == "WHEN":
                    self.eat("WHEN")
                    pattern = self.collect_until_colon().strip()
                    self.eat("COLON")
                    self.expect_newline()
                    case_body = self.parse_block(base_indent + 8)
                    cases.append((pattern, case_body))
                elif t2.kind == "OTHERWISE":
                    self.eat("OTHERWISE")
                    self.eat("COLON")
                    self.expect_newline()
                    otherwise_case = self.parse_block(base_indent + 8)
                    break
                else:
                    self.error("Expected 'when' or 'otherwise' in match")
            
            return Match(expr, cases, otherwise_case), base_indent

        # add statement (add value to array)
        if t.kind == "ADD":
            self.eat()
            # collect expression until "to"
            expr_parts = []
            while self.cur().kind != "TO":
                expr_parts.append(self.eat().text)
            self.eat("TO")
            array_name = self.eat("IDENT").text
            self.expect_newline()
            return ArrayAdd(" ".join(expr_parts).strip(), array_name), base_indent

        # for each loop
        if t.kind == "FOR":
            self.eat()
            self.eat("EACH")
            var_name = self.eat("IDENT").text
            self.eat("IN")
            array_name = self.eat("IDENT").text
            self.eat("COLON")
            self.expect_newline()
            body = self.parse_block(base_indent+4)
            return ForEach(var_name, array_name, body), base_indent

        self.error(f"Unrecognized statement starting with {t.kind}")

    def collect_until_colon(self) -> str:
        parts = []
        while self.cur().kind not in ("COLON","EOF"):
            parts.append(self.eat().text)
        return " ".join(parts)

# ---------- Codegen ----------

OPERATORS = [
    (" is not equal to ", "!="),
    (" is greater than or equal to ", ">="),
    (" is less than or equal to ", "<="),
    (" is greater than ", ">"),
    (" is less than ", "<"),
    (" is equal to ", "=="),
    (" plus ", " + "),
    (" minus ", " - "),
    (" times ", " * "),
    (" divided by ", " / "),
    (" and ", " && "),
    (" or ", " || "),
    (" not ", " ! "),
]

TYPE_MAP = {"Number":"Number","Decimal":"Decimal","Text":"Text","Boolean":"Boolean","list_of_Number":"AuroraArray","list_of_Text":"AuroraArray","list_of_Decimal":"AuroraArray","list_of_Boolean":"AuroraArray"}

def translate_expr(expr: str, sym: dict = None) -> str:
    if sym is None:
        sym = {}
    
    s = f" {expr.strip()} "
    
    # Handle enum variant references (EnumType.Variant -> proper enum value), only when not used as a constructor call
    import re
    enum_variant_pattern = r'([A-Z][A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w+)\b(?!\s*\()'
    def replace_enum_variant(match):
        enum_name = match.group(1)
        variant_name = match.group(2)
        # Create proper enum value with tag
        return f"({enum_name}){{.tag = {enum_name.upper()}_{variant_name.upper()}}}"
    s = re.sub(enum_variant_pattern, replace_enum_variant, s)

    # Handle enum variant constructors: Enum.Variant(arg) and Variant(arg)
    def replace_enum_variant_constructors(text):
        # Robust single-pass scanner that replaces full constructor calls atomically
        enum_types_local = {k[5:]: v for k, v in sym.items() if k.startswith("enum_") and isinstance(v, dict)}

        def read_ident(s, j):
            m = re.match(r'[A-Z][A-Za-z_]\w*', s[j:])
            if not m:
                return None, j
            return m.group(0), j + m.end()

        def find_matching_paren(s, j_open):
            depth = 0
            i = j_open
            while i < len(s):
                ch = s[i]
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        return i
                i += 1
            return -1

        i = 0
        out = []
        L = len(text)
        while i < L:
            # Skip spaces
            if text[i].isspace():
                out.append(text[i])
                i += 1
                continue

            # Try qualified form: Enum.Variant(...)
            save_i = i
            enum_name, k = read_ident(text, i)
            if enum_name and k < L and text[k:].lstrip().startswith('.'):
                # consume dot with optional spaces
                k2 = k
                while k2 < L and text[k2].isspace():
                    k2 += 1
                if k2 < L and text[k2] == '.':
                    k2 += 1
                    while k2 < L and text[k2].isspace():
                        k2 += 1
                    variant_name, k3 = read_ident(text, k2)
                    if variant_name:
                        # require '('
                        k4 = k3
                        while k4 < L and text[k4].isspace():
                            k4 += 1
                        if k4 < L and text[k4] == '(':
                            close = find_matching_paren(text, k4)
                            if close != -1:
                                args_text = text[k4 + 1:close].strip()
                                enum_key = f"enum_{enum_name}"
                                if enum_key in sym and isinstance(sym[enum_key], dict) and variant_name in sym[enum_key]:
                                    payload_type = sym[enum_key][variant_name]
                                    if payload_type:
                                        arg_c = translate_expr(args_text, sym) if args_text != "" else ""
                                        ctor = f"({enum_name}){{.tag = {enum_name.upper()}_{variant_name.upper()}, .data.{variant_name.lower()} = {arg_c}}}"
                                    else:
                                        ctor = f"({enum_name}){{.tag = {enum_name.upper()}_{variant_name.upper()}}}"
                                    out.append(ctor)
                                    i = close + 1
                                    continue
            # Try unqualified form: Variant(...)
            i = save_i
            variant_name, k = read_ident(text, i)
            if variant_name:
                # Do not collide with known functions/structs/enums types or lowercase starts
                if f"func_{variant_name}" in sym or f"struct_{variant_name}" in sym or variant_name in enum_types_local:
                    # Not an unqualified variant; just copy char and continue
                    out.append(text[i])
                    i += 1
                    continue
                # require '('
                k2 = k
                while k2 < L and text[k2].isspace():
                    k2 += 1
                if k2 < L and text[k2] == '(':
                    close = find_matching_paren(text, k2)
                    if close != -1:
                        # figure out which enum this variant belongs to (must be unique)
                        candidates = [en for en, variants in enum_types_local.items() if variant_name in variants]
                        if len(candidates) == 1:
                            enum_name = candidates[0]
                            payload_type = enum_types_local[enum_name][variant_name]
                            args_text = text[k2 + 1:close].strip()
                            if payload_type:
                                arg_c = translate_expr(args_text, sym) if args_text != "" else ""
                                ctor = f"({enum_name}){{.tag = {enum_name.upper()}_{variant_name.upper()}, .data.{variant_name.lower()} = {arg_c}}}"
                            else:
                                ctor = f"({enum_name}){{.tag = {enum_name.upper()}_{variant_name.upper()}}}"
                            out.append(ctor)
                            i = close + 1
                            continue
            # Fallback: copy one char
            out.append(text[i])
            i += 1

        return "".join(out)

    s = replace_enum_variant_constructors(s)
    
    # Handle array indexing (array[index])
    import re
    array_index_pattern = r'([A-Za-z_]\w*)\s*\[\s*([^\]]+)\s*\]'
    if re.search(array_index_pattern, expr):
        def replace_array_access(match):
            array_name = match.group(1)
            index_expr = match.group(2)
            # Determine array type from symbol table
            array_type = sym.get(array_name)
            if array_type == "list_of_Number":
                return f"aurora_array_get_number(&{array_name}, {translate_expr(index_expr, sym)})"
            elif array_type == "list_of_Text":
                return f"aurora_array_get_text(&{array_name}, {translate_expr(index_expr, sym)})"
            else:
                # Default to number for backward compatibility
                return f"aurora_array_get_number(&{array_name}, {translate_expr(index_expr, sym)})"
        s = re.sub(array_index_pattern, replace_array_access, s)
    
    # Handle "length of array" expressions
    length_pattern = r'length\s+of\s+([A-Za-z_]\w+)'
    if re.search(length_pattern, expr):
        def replace_length(match):
            array_name = match.group(1)
            return f"aurora_array_length(&{array_name})"
        s = re.sub(length_pattern, replace_length, s)
    
    # Handle array literals [1, 2, 3]
    array_literal_pattern = r'\[\s*([^\]]*)\s*\]'
    if re.search(array_literal_pattern, expr):
        def replace_array_literal(match):
            elements_str = match.group(1).strip()
            if not elements_str:
                # Empty array
                return "aurora_array_create()"
            else:
                # Parse elements
                elements = []
                current_element = ""
                paren_depth = 0
                bracket_depth = 0
                
                for char in elements_str:
                    if char == ',' and paren_depth == 0 and bracket_depth == 0:
                        elements.append(current_element.strip())
                        current_element = ""
                    else:
                        if char == '(':
                            paren_depth += 1
                        elif char == ')':
                            paren_depth -= 1
                        elif char == '[':
                            bracket_depth += 1
                        elif char == ']':
                            bracket_depth -= 1
                        current_element += char
                
                if current_element.strip():
                    elements.append(current_element.strip())
                
                # Generate array creation using specific functions based on size
                if elements:
                    first_elem = elements[0]
                    count = len(elements)
                    translated_elements = [translate_expr(elem, sym) for elem in elements]
                    
                    # Check if it's a string literal
                    if ((first_elem.startswith('"') and first_elem.endswith('"')) or 
                        (first_elem.startswith("'") and first_elem.endswith("'"))):
                        # Text array
                        if count <= 3:
                            return f"aurora_create_text_array_{count}({', '.join(translated_elements)})"
                        else:
                            # For larger arrays, fall back to manual creation
                            return f"aurora_array_from_elements({count}, {', '.join(translated_elements)})"
                    # Check if it's a boolean literal
                    elif first_elem in ("true", "false"):
                        # Boolean array
                        if count <= 3:
                            return f"aurora_create_boolean_array_{count}({', '.join(translated_elements)})"
                        else:
                            return f"aurora_array_from_elements({count}, {', '.join(translated_elements)})"
                    # Check if it's a decimal literal
                    elif re.match(r'^\d+\.\d+$', first_elem):
                        # Decimal array - fall back to generic for now
                        return f"aurora_array_from_elements({count}, {', '.join(translated_elements)})"
                    # Check if it's a number literal
                    elif re.match(r'^\d+$', first_elem):
                        # Number array
                        if count <= 5:
                            return f"aurora_create_number_array_{count}({', '.join(translated_elements)})"
                        else:
                            return f"aurora_array_from_elements({count}, {', '.join(translated_elements)})"
                    else:
                        # Default to generic for complex expressions
                        return f"aurora_array_from_elements({count}, {', '.join(translated_elements)})"
                else:
                    return "aurora_array_create()"
        
        s = re.sub(array_literal_pattern, replace_array_literal, s)
    
    # Handle field access (dot notation)
    # Look for patterns like "variable.field"
    field_access_pattern = r'([A-Za-z_]\w*)\.([A-Za-z_]\w*)'
    if re.search(field_access_pattern, expr):
        # Validate field access against struct types
        match = re.search(field_access_pattern, expr)
        if match:
            var_name = match.group(1)
            field_name = match.group(2)
            
            # Check if the variable is a known struct type
            var_type = sym.get(var_name)
            if var_type and f"struct_{var_type}" in sym:
                struct_fields = sym[f"struct_{var_type}"]
                if field_name in struct_fields:
                    # Valid field access - replace with C struct access
                    s = re.sub(field_access_pattern, r'\1.\2', s)
                else:
                    # Invalid field access - this should be caught by type checker
                    s = re.sub(field_access_pattern, r'\1.\2', s)
            else:
                # Replace anyway for now - type checker will catch invalid access
                s = re.sub(field_access_pattern, r'\1.\2', s)
    
    # Handle constructor calls - simpler approach that processes all constructors
    def replace_constructors(text):
        # Keep replacing until no more constructors are found
        changed = True
        while changed:
            changed = False
            constructor_pattern = r'([A-Z][A-Za-z_]\w*)\s*\('
            
            for match in re.finditer(constructor_pattern, text):
                type_name = match.group(1)
                start_pos = match.start()
                
                
                # Find the matching closing parenthesis
                paren_count = 0
                pos = match.end() - 1  # Start at the opening parenthesis
                end_pos = -1
                
                for i in range(pos, len(text)):
                    if text[i] == '(':
                        paren_count += 1
                    elif text[i] == ')':
                        paren_count -= 1
                        if paren_count == 0:
                            end_pos = i
                            break
                
                if end_pos == -1:
                    continue  # Malformed expression, skip this match
                
                # Extract the arguments
                args_text = text[match.end():end_pos].strip()
                
                
                # Check if this is a struct constructor
                if f"struct_{type_name}" in sym:
                    struct_fields = sym[f"struct_{type_name}"]
                    if args_text:
                        # Parse arguments respecting nested parentheses
                        def parse_arguments(args_str):
                            args = []
                            current_arg = ""
                            paren_depth = 0
                            
                            for char in args_str:
                                if char == ',' and paren_depth == 0:
                                    args.append(current_arg.strip())
                                    current_arg = ""
                                else:
                                    if char == '(':
                                        paren_depth += 1
                                    elif char == ')':
                                        paren_depth -= 1
                                    current_arg += char
                            
                            if current_arg.strip():
                                args.append(current_arg.strip())
                            
                            return args
                        
                        arg_list = parse_arguments(args_text)
                        field_names = list(struct_fields.keys())
                        if len(arg_list) == len(field_names):
                            field_assignments = [f".{field} = {arg}" for field, arg in zip(field_names, arg_list)]
                            struct_literal = f"({type_name}){{{', '.join(field_assignments)}}}"
                            text = text[:start_pos] + struct_literal + text[end_pos + 1:]
                            changed = True
                            break  # Start over since text has changed
                    else:
                        # Empty constructor - zero initialize
                        struct_literal = f"({type_name}){{0}}"
                        text = text[:start_pos] + struct_literal + text[end_pos + 1:]
                        changed = True
                        break  # Start over since text has changed
        
        return text
    
    s = replace_constructors(s)
    
    # Handle function calls - fix parentheses and comma spacing
    func_call_pattern = r'([A-Za-z_]\w*)\s*\(\s*([^)]*)\s*\)'
    def replace_function_call(match):
        func_name = match.group(1)
        args_str = match.group(2).strip()
        if args_str:
            # Clean up argument spacing
            args = [arg.strip() for arg in args_str.split(',')]
            return f"{func_name}({', '.join(args)})"
        else:
            return f"{func_name}()"
    s = re.sub(func_call_pattern, replace_function_call, s)
    
    # Fix malformed function calls that have extra spaces: "func_name ( args )" -> "func_name(args)"
    malformed_call_pattern = r'([A-Za-z_]\w*)\s+\(\s*([^)]*)\s*\)'
    def fix_malformed_call(match):
        func_name = match.group(1)
        args_str = match.group(2).strip()
        if args_str:
            # Clean up argument spacing
            args = [arg.strip() for arg in args_str.split(',')]
            return f"{func_name}({', '.join(args)})"
        else:
            return f"{func_name}()"
    s = re.sub(malformed_call_pattern, fix_malformed_call, s)
    
    # Handle string concatenation specially before other operators
    # Check if this is string concatenation (contains " plus " and has string literals or text variables)
    if " plus " in s:
        # Split by " plus " and check if any operand is a string
        parts = s.split(" plus ")
        has_string = False
        for part in parts:
            part_trimmed = part.strip()
            # Check if it's a string literal
            if ((part_trimmed.startswith('"') and part_trimmed.endswith('"')) or 
                (part_trimmed.startswith("'") and part_trimmed.endswith("'"))):
                has_string = True
                break
            # Check if it's a text variable or field access that returns text
            elif re.match(r'^[A-Za-z_]\w*$', part_trimmed):
                var_type = sym.get(part_trimmed)
                if var_type == "Text":
                    has_string = True
                    break
            elif re.search(r'[A-Za-z_]\w*\.[A-Za-z_]\w*', part_trimmed):
                # Field access - try to determine if it's text
                field_match = re.search(r'([A-Za-z_]\w*)\.([A-Za-z_]\w*)', part_trimmed)
                if field_match:
                    var_name = field_match.group(1)
                    field_name = field_match.group(2)
                    var_type = sym.get(var_name)
                    if var_type and f"struct_{var_type}" in sym:
                        struct_fields = sym[f"struct_{var_type}"]
                        field_type = struct_fields.get(field_name)
                        if field_type == "Text":
                            has_string = True
                            break
        
        if has_string:
            # This is string concatenation - use aurora_concat_text function
            # For now, handle simple binary concatenation
            if len(parts) == 2:
                left = parts[0].strip()
                right = parts[1].strip()
                s = f"aurora_concat_text({left}, {right})"
            else:
                # Multiple concatenations - chain them
                result = parts[0].strip()
                for i in range(1, len(parts)):
                    result = f"aurora_concat_text({result}, {parts[i].strip()})"
                s = result
        else:
            # Regular numeric addition - handle with normal operators
            for eng, c in OPERATORS:
                s = s.replace(eng, c)
    else:
        # Handle other operators
        for eng, c in OPERATORS:
            s = s.replace(eng, c)
    
    return s.strip()

def emit_block(out: list, body: List[Node], sym: dict, local_vars: dict = None):
    if local_vars is None:
        local_vars = {}
    for st in body:
        emit_stmt(out, st, sym, local_vars)

def emit_stmt(out: list, n: Node, sym: dict, local_vars: dict = None):
    import re
    if local_vars is None:
        local_vars = {}
    
    if isinstance(n, FuncDef):
        # Register function return type in symbol table
        if n.name != "main":
            sym[f"func_{n.name}"] = n.ret_type
        
        if n.name == "main":
            out.append("int main(void) {")
        else:
            params = ", ".join(f"{TYPE_MAP.get(t,t)} {name}" for name, t in n.params)
            out.append(f"{TYPE_MAP.get(n.ret_type,n.ret_type)} {n.name}({params})"+" {")
        
        # Create local scope for function parameters
        func_local_vars = dict(local_vars)
        for param_name, param_type in n.params:
            func_local_vars[param_name] = param_type
        
        inner = dict(sym)  # Copy global symbol table to local scope
        emit_block(out, n.body, inner, func_local_vars)
        out.append("}")
    elif isinstance(n, Let):
        sym[n.name] = n.typ
        if n.expr:
            # Always translate the expression properly
            translated_expr = translate_expr(n.expr, sym)
            
            # Post-process the generated line to fix function call syntax issues
            line_to_emit = f"{TYPE_MAP.get(n.typ,n.typ)} {n.name} = {translated_expr};"
            
            # Fix malformed function calls in variable declarations
            # Pattern: "Type var = func_name ( args );" -> "Type var = func_name(args);"
            import re
            malformed_pattern = r'^(\w+\s+\w+\s*=\s*)([A-Za-z_]\w*)\s+\(\s*([^)]*)\s*\)\s*;$'
            match = re.match(malformed_pattern, line_to_emit)
            if match:
                prefix = match.group(1)  # "Type var = "
                func_name = match.group(2)  # function name
                args = match.group(3).strip()  # arguments
                
                # Check if this is a known function
                if f"func_{func_name}" in sym:
                    if args:
                        line_to_emit = f"{prefix}{func_name}({args});"
                    else:
                        line_to_emit = f"{prefix}{func_name}();"
            
            out.append(line_to_emit)
        else:
            # Determine appropriate default value based on type
            if n.typ in ("Number", "Decimal"):
                default = "0"
            elif n.typ == "Text":
                default = '""'
            elif n.typ == "Boolean":
                default = "false"
            else:
                # User-defined type (struct or enum) - use zero initialization
                default = "{0}"
            out.append(f"{TYPE_MAP.get(n.typ,n.typ)} {n.name} = {default};")
    elif isinstance(n, Assign):
        out.append(f"{n.name} = {translate_expr(n.expr, sym)};")
    elif isinstance(n, FieldAssign):
        # Generate field assignment: struct.field = value
        out.append(f"{n.struct_name}.{n.field_name} = {translate_expr(n.expr, sym)};")
    elif isinstance(n, If):
        out.append(f"if ({translate_expr(n.cond, sym)}) "+"{")
        emit_block(out, n.then_body, dict(sym), local_vars)
        out.append("}")
        for ec, eb in n.elifs:
            out.append(f"else if ({translate_expr(ec, sym)}) "+"{")
            emit_block(out, eb, dict(sym), local_vars)
            out.append("}")
        if n.else_body is not None:
            out.append("else {")
            emit_block(out, n.else_body, dict(sym), local_vars)
            out.append("}")
    elif isinstance(n, While):
        out.append(f"while ({translate_expr(n.cond, sym)}) "+"{")
        emit_block(out, n.body, dict(sym), local_vars)
        out.append("}")
    elif isinstance(n, Label):
        out.append(f"{n.name}:;")
    elif isinstance(n, Goto):
        out.append(f"goto {n.name};")
    elif isinstance(n, Print):
        expr = n.expr.strip()
        def print_expr(e: str):
            # direct symbol lookup first
            if e in sym:
                vtype = sym.get(e)
                if vtype == "Text":
                    out.append(f'aurora_print_text({e});')
                elif vtype == "Decimal":
                    out.append(f'aurora_print_decimal({e});')
                elif vtype == "Boolean":
                    out.append(f'aurora_print_boolean({e});')
                elif f"enum_{vtype}" in sym:
                    out.append(f'#if FAIRBEAR_ENUM_PRETTY')
                    out.append(f'aurora_print_text({vtype}_tag_names[{e}.tag]);')
                    out.append(f'#else')
                    out.append(f'aurora_print_number({e}.tag);')
                    out.append(f'#endif')
                else:
                    out.append(f'aurora_print_number({e});')
                return
            # string literal?
            if (e.startswith('"') and e.endswith('"')) or (e.startswith("'") and e.endswith("'")):
                out.append(f'aurora_print_text({e});')
            # check for array access - pattern: array_name[index]
            elif re.match(r'^[A-Za-z_]\w*\s*\[\s*[^\]]+\s*\]$', e.strip()):
                array_match = re.match(r'^([A-Za-z_]\w*)\s*\[', e.strip())
                if array_match:
                    array_name = array_match.group(1)
                    array_type = sym.get(array_name)
                    if array_type == "list_of_Text":
                        out.append(f'aurora_print_text({translate_expr(e, sym)});')
                    elif array_type == "list_of_Decimal":
                        out.append(f'aurora_print_decimal({translate_expr(e, sym)});')
                    elif array_type == "list_of_Boolean":
                        out.append(f'aurora_print_boolean({translate_expr(e, sym)});')
                    else:
                        # Default to number for list_of_Number or unknown
                        out.append(f'aurora_print_number({translate_expr(e, sym)});')
                else:
                    out.append(f'aurora_print_number({translate_expr(e, sym)});')
            # check for function calls - look for pattern: function_name(args)
            elif re.match(r'^[A-Za-z_]\w*\s*\(.*\)$', e.strip()):
                # This is a function call - we need to determine return type
                func_match = re.match(r'^([A-Za-z_]\w*)', e.strip())
                if func_match:
                    func_name = func_match.group(1)
                    # Look up function return type in symbol table
                    func_type = sym.get(f"func_{func_name}")
                    if func_type == "Text":
                        out.append(f'aurora_print_text({translate_expr(e, sym)});')
                    elif func_type == "Decimal":
                        out.append(f'aurora_print_decimal({translate_expr(e, sym)});')
                    elif func_type == "Boolean":
                        out.append(f'aurora_print_boolean({translate_expr(e, sym)});')
                    elif func_type and f"enum_{func_type}" in sym:
                        out.append(f'#if FAIRBEAR_ENUM_PRETTY')
                        out.append(f'aurora_print_text({func_type}_tag_names[{translate_expr(e, sym)}.tag]);')
                        out.append(f'#else')
                        out.append(f'aurora_print_number({translate_expr(e, sym)}.tag);')
                        out.append(f'#endif')
                    else:
                        # Default to number for unknown functions or Number return type
                        out.append(f'aurora_print_number({translate_expr(e, sym)});')
                else:
                    out.append(f'aurora_print_number({translate_expr(e, sym)});')
            elif re.match(r'^[A-Za-z_]\w*$', e):
                vtype = sym.get(e)
                if vtype == "Text":
                    out.append(f'aurora_print_text({e});')
                elif vtype == "Decimal":
                    out.append(f'aurora_print_decimal({e});')
                elif vtype == "Boolean":
                    out.append(f'aurora_print_boolean({e});')
                else:
                    out.append(f'aurora_print_number({e});')
            else:
                # Complex expression - try to infer type
                translated = translate_expr(e, sym)
                
                # Check if it contains string concatenation (plus with text)
                if " plus " in e and ('"' in e or "'" in e):
                    out.append(f'aurora_print_text({translated});')
                # Check for field access that might be text
                elif re.search(r'[A-Za-z_]\w*\.[A-Za-z_]\w*', e):
                    # Try to determine field type
                    field_match = re.search(r'([A-Za-z_]\w*)\.([A-Za-z_]\w*)', e)
                    if field_match:
                        var_name = field_match.group(1)
                        field_name = field_match.group(2)
                        var_type = sym.get(var_name)
                        if var_type and f"struct_{var_type}" in sym:
                            struct_fields = sym[f"struct_{var_type}"]
                            field_type = struct_fields.get(field_name)
                            if field_type == "Text":
                                out.append(f'aurora_print_text({translated});')
                            elif field_type == "Decimal":
                                out.append(f'aurora_print_decimal({translated});')
                            elif field_type == "Boolean":
                                out.append(f'aurora_print_boolean({translated});')
                            elif field_type and f"enum_{field_type}" in sym:
                                out.append(f'#if FAIRBEAR_ENUM_PRETTY')
                                out.append(f'aurora_print_text({field_type}_tag_names[{translated}.tag]);')
                                out.append(f'#else')
                                out.append(f'aurora_print_number({translated}.tag);')
                                out.append(f'#endif')
                            else:
                                out.append(f'aurora_print_number({translated});')
                        else:
                            # Check if this might be a function parameter
                            if var_name in local_vars if 'local_vars' in locals() else {}:
                                param_type = local_vars[var_name]
                                if param_type and f"struct_{param_type}" in sym:
                                    struct_fields = sym[f"struct_{param_type}"]
                                    field_type = struct_fields.get(field_name)
                                    if field_type == "Text":
                                        out.append(f'aurora_print_text({translated});')
                                    elif field_type == "Decimal":
                                        out.append(f'aurora_print_decimal({translated});')
                                    elif field_type == "Boolean":
                                        out.append(f'aurora_print_boolean({translated});')
                                    else:
                                        out.append(f'aurora_print_number({translated});')
                                else:
                                    out.append(f'aurora_print_number({translated});')
                            else:
                                out.append(f'aurora_print_number({translated});')
                    else:
                        out.append(f'aurora_print_number({translated});')
                elif re.search(r'[0-9]+\.[0-9]', e):
                    out.append(f'aurora_print_decimal({translated});')
                else:
                    out.append(f'aurora_print_number({translated});')
        print_expr(expr)
        if n.newline:
            out.append('aurora_print_newline();')
    elif isinstance(n, Return):
        out.append(f"return {translate_expr(n.expr, sym)};")
    elif isinstance(n, StructDef):
        # Generate C struct definition
        out.append(f"typedef struct {{")
        for field_name, field_type in n.fields:
            c_type = TYPE_MAP.get(field_type, field_type)
            out.append(f"    {c_type} {field_name};")
        out.append(f"}} {n.name};")
        out.append("")
        
        # Register struct type in symbol table
        sym[f"struct_{n.name}"] = {field_name: field_type for field_name, field_type in n.fields}
    elif isinstance(n, EnumDef):
        # Generate C tagged union for enum
        out.append(f"typedef enum {{")
        for i, (variant_name, _) in enumerate(n.variants):
            out.append(f"    {n.name.upper()}_{variant_name.upper()} = {i},")
        out.append(f"}} {n.name}_Tag;")
        out.append("")
        
        out.append(f"typedef struct {{")
        out.append(f"    {n.name}_Tag tag;")
        out.append(f"    union {{")
        for variant_name, payload_type in n.variants:
            if payload_type:
                c_type = TYPE_MAP.get(payload_type, payload_type)
                out.append(f"        {c_type} {variant_name.lower()};")
        out.append(f"    }} data;")
        out.append(f"}} {n.name};")
        out.append("")
        # Tag names for pretty printing
        names_init = ", ".join(f'"{vn}"' for vn, _ in n.variants)
        out.append(f'static const char* {n.name}_tag_names[] = {{{names_init}}};')
        out.append("")
        
        # Register enum type in symbol table
        sym[f"enum_{n.name}"] = {variant_name: payload_type for variant_name, payload_type in n.variants}
    elif isinstance(n, Match):
        # Generate C switch statement for match
        expr_c = translate_expr(n.expr)
        out.append(f"switch ({expr_c}.tag) {{")
        
        # We need to determine the enum type from the expression
        # For now, assume the expression is a simple variable name
        expr_var = n.expr.strip()
        enum_type = sym.get(expr_var)
        
        # If we can't get the enum type directly, try to infer it from the expression
        if not enum_type:
            # Check if the expression contains a field access like "variable.field"
            import re
            field_match = re.search(r'([A-Za-z_]\w*)\.([A-Za-z_]\w*)', expr_var)
            if field_match:
                var_name = field_match.group(1)
                field_name = field_match.group(2)
                var_type = sym.get(var_name)
                if var_type and f"struct_{var_type}" in sym:
                    struct_fields = sym[f"struct_{var_type}"]
                    enum_type = struct_fields.get(field_name)
        
        for pattern, case_body in n.cases:
            # Support patterns with optional payload binding: "Variant" or "Variant(name)"
            raw = pattern.strip()
            m = re.match(r'^([A-Za-z_]\w*)\s*(?:\(\s*([A-Za-z_]\w*)\s*\))?$', raw)
            variant_name = m.group(1) if m else raw
            binder_name = m.group(2) if m and m.lastindex and m.lastindex >= 2 else None

            enum_used = enum_type
            if enum_used:
                enum_constant = f"{enum_used.upper()}_{variant_name.upper()}"
                out.append(f"case {enum_constant}: {{")
            else:
                # Try to infer enum type from registered enum types
                found_enum = None
                for enum_name, enum_info in sym.items():
                    if enum_name.startswith("enum_") and isinstance(enum_info, dict):
                        actual_enum_name = enum_name[5:]  # Remove "enum_" prefix
                        if variant_name in enum_info:
                            found_enum = actual_enum_name
                            break

                if found_enum:
                    enum_used = found_enum
                    enum_constant = f"{found_enum.upper()}_{variant_name.upper()}"
                    out.append(f"case {enum_constant}: {{")
                else:
                    # Fallback to comment if we can't determine the type
                    out.append(f"case /* {variant_name} */: {{")

            # If there is a binder and the variant carries a payload, bind it as a local
            body_sym = dict(sym)
            if enum_used and binder_name:
                payload_info = sym.get(f"enum_{enum_used}", {})
                payload_type = payload_info.get(variant_name) if isinstance(payload_info, dict) else None
                if payload_type:
                    ctype = TYPE_MAP.get(payload_type, payload_type)
                    out.append(f"{ctype} {binder_name} = {expr_c}.data.{variant_name.lower()};")
                    body_sym[binder_name] = payload_type

            emit_block(out, case_body, body_sym, local_vars)
            out.append("break;")
            out.append("}")
        
        if n.otherwise_case:
            out.append("default: {")
            emit_block(out, n.otherwise_case, dict(sym), local_vars)
            out.append("}")
        
        out.append("}")
    elif isinstance(n, ArrayIndexAssign):
        # Generate array index assignment: array[index] = value
        array_type = sym.get(n.array_name)
        if array_type == "list_of_Number":
            out.append(f"aurora_array_set_number(&{n.array_name}, {translate_expr(n.index, sym)}, {translate_expr(n.expr, sym)});")
        elif array_type == "list_of_Text":
            out.append(f"aurora_array_set_text(&{n.array_name}, {translate_expr(n.index, sym)}, {translate_expr(n.expr, sym)});")
        else:
            # Default to number for backward compatibility
            out.append(f"aurora_array_set_number(&{n.array_name}, {translate_expr(n.index, sym)}, {translate_expr(n.expr, sym)});")
    elif isinstance(n, ArrayAdd):
        # Generate array add: add value to array
        array_type = sym.get(n.array_name)
        if array_type == "list_of_Number":
            out.append(f"aurora_array_add_number(&{n.array_name}, {translate_expr(n.expr, sym)});")
        elif array_type == "list_of_Text":
            out.append(f"aurora_array_add_text(&{n.array_name}, {translate_expr(n.expr, sym)});")
        else:
            # Default to number for backward compatibility
            out.append(f"aurora_array_add_number(&{n.array_name}, {translate_expr(n.expr, sym)});")
    elif isinstance(n, ForEach):
        # Generate for-each loop: for each var in array
        array_type = sym.get(n.array_name)
        
        # Determine element type from array type
        if array_type == "list_of_Number":
            element_type = "Number"
        elif array_type == "list_of_Text":
            element_type = "Text"
        elif array_type == "list_of_Boolean":
            element_type = "Boolean"
        elif array_type == "list_of_Decimal":
            element_type = "Decimal"
        elif array_type and array_type.startswith("list_of_"):
            # Custom type array like list_of_Task
            element_type = array_type[8:]  # Remove "list_of_" prefix
        else:
            # Default to Number for backward compatibility
            element_type = "Number"
        
        # Generate C for loop
        out.append(f"for (Number __i = 0; __i < aurora_array_length(&{n.array_name}); __i++) {{")
        
        # Declare loop variable and get array element
        if array_type == "list_of_Number":
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_number(&{n.array_name}, __i);")
        elif array_type == "list_of_Text":
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_text(&{n.array_name}, __i);")
        elif array_type == "list_of_Boolean":
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_boolean(&{n.array_name}, __i);")
        elif array_type == "list_of_Decimal":
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_decimal(&{n.array_name}, __i);")
        elif array_type and array_type.startswith("list_of_"):
            # Custom type array - use generic getter that returns the struct
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_struct(&{n.array_name}, __i);")
        else:
            # Default to number
            out.append(f"    {TYPE_MAP.get(element_type, element_type)} {n.var_name} = aurora_array_get_number(&{n.array_name}, __i);")
        
        # Add loop variable to symbol table for the loop body
        loop_sym = dict(sym)
        loop_sym[n.var_name] = element_type
        
        # Generate loop body
        emit_block(out, n.body, loop_sym, local_vars)
        out.append("}")
    else:
        raise SystemExit(f"Unhandled node: {n}")

# ---------- Type Checker (Inline) ----------

def check_match_exhaustiveness(match_node: Match, enum_type: str, enum_variants: dict, errors: list):
    """Check if a match statement covers all enum variants"""
    if not enum_type or enum_type not in enum_variants:
        return  # Can't check exhaustiveness without knowing the enum type
    
    # Get all variants for this enum
    all_variants = set(enum_variants[enum_type].keys())
    
    # Get covered variants from match cases
    covered_variants = set()
    for pattern, _ in match_node.cases:
        raw = pattern.strip()
        m = re.match(r'^([A-Za-z_]\w*)\s*(?:\(\s*[A-Za-z_]\w*\s*\))?$', raw)
        variant_name = m.group(1) if m else raw
        if variant_name in all_variants:
            covered_variants.add(variant_name)
    
    # Check for missing variants
    missing_variants = all_variants - covered_variants
    
    if missing_variants and not match_node.otherwise_case:
        # Missing variants and no otherwise clause
        missing_list = ", ".join(sorted(missing_variants))
        errors.append(f"Match statement is not exhaustive. Missing variants: {missing_list}")
        errors.append(f"Hint: Add 'when {list(missing_variants)[0]}:' cases or use 'otherwise:' to handle remaining cases")
    elif not missing_variants and match_node.otherwise_case:
        # All variants covered but has unnecessary otherwise
        errors.append(f"Match statement has unnecessary 'otherwise' clause - all variants are already covered")
        errors.append(f"Hint: Remove the 'otherwise:' clause or remove some 'when' cases")

def type_check_ast(ast: Program) -> tuple[bool, List[str]]:
    """Simple type checker for basic type errors"""
    errors = []
    
    # Track variable types, function signatures, and user-defined types
    vars_types = {}
    func_types = {}
    struct_types = {}  # struct_name -> {field_name: field_type}
    enum_types = {}    # enum_name -> {variant_name: payload_type}
    
    # First pass: collect type definitions and function signatures
    for node in ast.body:
        if isinstance(node, FuncDef) and node.name != "main":
            func_types[node.name] = node.ret_type
        elif isinstance(node, StructDef):
            struct_types[node.name] = {field_name: field_type for field_name, field_type in node.fields}
        elif isinstance(node, EnumDef):
            enum_types[node.name] = {variant_name: payload_type for variant_name, payload_type in node.variants}
    
    # Second pass: check statements
    def check_node(node, local_vars=None):
        if local_vars is None:
            local_vars = {}
        
        if isinstance(node, FuncDef):
            # Create local scope for function
            func_vars = dict(local_vars)
            # Add parameters
            for param_name, param_type in node.params:
                func_vars[param_name] = param_type
            
            # Check function body
            for stmt in node.body:
                check_node(stmt, func_vars)
        
        elif isinstance(node, Let):
            # Check variable declaration
            if node.expr:
                expr_type = infer_expr_type(node.expr, local_vars, func_types)
                if expr_type and expr_type != node.typ:
                    errors.append(f"Cannot assign {expr_type} to {node.typ} in variable '{node.name}'")
            
            # Add variable to scope
            local_vars[node.name] = node.typ
            vars_types[node.name] = node.typ
        
        elif isinstance(node, Assign):
            # Check assignment
            if node.name not in local_vars and node.name not in vars_types:
                errors.append(f"Undefined variable '{node.name}'")
            else:
                var_type = local_vars.get(node.name) or vars_types.get(node.name)
                expr_type = infer_expr_type(node.expr, local_vars, func_types)
                if expr_type and expr_type != var_type:
                    errors.append(f"Cannot assign {expr_type} to {var_type} in assignment to '{node.name}'")
        
        elif isinstance(node, FieldAssign):
            # Check field assignment
            if node.struct_name not in local_vars and node.struct_name not in vars_types:
                errors.append(f"Undefined variable '{node.struct_name}'")
            else:
                struct_type = local_vars.get(node.struct_name) or vars_types.get(node.struct_name)
                if struct_type in struct_types:
                    struct_fields = struct_types[struct_type]
                    if node.field_name not in struct_fields:
                        errors.append(f"Field '{node.field_name}' does not exist in struct '{struct_type}'")
                    else:
                        field_type = struct_fields[node.field_name]
                        expr_type = infer_expr_type(node.expr, local_vars, func_types)
                        if expr_type and expr_type != field_type:
                            errors.append(f"Cannot assign {expr_type} to {field_type} in field assignment to '{node.struct_name}.{node.field_name}'")
                else:
                    errors.append(f"Variable '{node.struct_name}' is not a struct type")
        
        elif isinstance(node, If):
            # Check condition
            cond_type = infer_expr_type(node.cond, local_vars, func_types)
            if cond_type and cond_type not in ("Boolean", None):
                errors.append(f"Condition must be Boolean; found {cond_type}")
            
            # Check branches
            for stmt in node.then_body:
                check_node(stmt, local_vars)
            for elif_cond, elif_body in node.elifs:
                elif_cond_type = infer_expr_type(elif_cond, local_vars, func_types)
                if elif_cond_type and elif_cond_type not in ("Boolean", None):
                    errors.append(f"Condition must be Boolean; found {elif_cond_type}")
                for stmt in elif_body:
                    check_node(stmt, local_vars)
            if node.else_body:
                for stmt in node.else_body:
                    check_node(stmt, local_vars)
        
        elif isinstance(node, While):
            # Check condition
            cond_type = infer_expr_type(node.cond, local_vars, func_types)
            if cond_type and cond_type not in ("Boolean", None):
                errors.append(f"While condition must be Boolean; found {cond_type}")
            
            # Check body
            for stmt in node.body:
                check_node(stmt, local_vars)
        
        elif isinstance(node, Match):
            # Check match statement exhaustiveness
            expr_var = node.expr.strip()
            enum_type = local_vars.get(expr_var) or vars_types.get(expr_var)
            if enum_type:
                check_match_exhaustiveness(node, enum_type, enum_types, errors)
            
            # Check match cases (support optional payload binding: Variant or Variant(name))
            for pattern, case_body in node.cases:
                raw = pattern.strip()
                m = re.match(r'^([A-Za-z_]\w*)\s*(?:\(\s*([A-Za-z_]\w*)\s*\))?$', raw)
                variant = m.group(1) if m else raw
                binder = m.group(2) if m and m.lastindex and m.lastindex >= 2 else None

                case_scope = local_vars
                if enum_type and variant in enum_types.get(enum_type, {}):
                    payload_type = enum_types[enum_type][variant]
                    if binder:
                        if payload_type is None:
                            errors.append(f"Cannot bind payload for tag-only variant '{variant}'")
                        else:
                            cs = dict(local_vars)
                            cs[binder] = payload_type
                            case_scope = cs

                for stmt in case_body:
                    check_node(stmt, case_scope)
            
            # Check otherwise case
            if node.otherwise_case:
                for stmt in node.otherwise_case:
                    check_node(stmt, local_vars)
        
        elif isinstance(node, Print):
            # Check print expression
            infer_expr_type(node.expr, local_vars, func_types)
    
    def infer_expr_type(expr_str: str, local_vars: dict, func_types: dict) -> Optional[str]:
        """Infer the type of an expression"""
        expr = expr_str.strip()
        
        # String literal
        if (expr.startswith('"') and expr.endswith('"')) or (expr.startswith("'") and expr.endswith("'")):
            return "Text"
        
        # Boolean literal
        if expr in ("true", "false"):
            return "Boolean"
        
        # Number literal
        if re.match(r'^\d+$', expr):
            return "Number"
        
        # Decimal literal
        if re.match(r'^\d+\.\d+$', expr):
            return "Decimal"
        
        # Variable reference
        if re.match(r'^[A-Za-z_]\w*$', expr):
            if expr in local_vars:
                return local_vars[expr]
            elif expr in vars_types:
                return vars_types[expr]
            else:
                errors.append(f"Undefined variable '{expr}'")
                return None
        
        # Helper: parse arguments at top level (no nested commas)
        def parse_arguments(args_str: str) -> List[str]:
            args = []
            current = ""
            depth_paren = 0
            depth_bracket = 0
            for ch in args_str:
                if ch == ',' and depth_paren == 0 and depth_bracket == 0:
                    if current.strip():
                        args.append(current.strip())
                    current = ""
                else:
                    if ch == '(':
                        depth_paren += 1
                    elif ch == ')':
                        depth_paren -= 1
                    elif ch == '[':
                        depth_bracket += 1
                    elif ch == ']':
                        depth_bracket -= 1
                    current += ch
            if current.strip():
                args.append(current.strip())
            return args

        # Qualified enum variant constructor: Enum.Variant(...)
        m = re.match(r'^([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)\s*\((.*)\)$', expr)
        if m:
            enum_name = m.group(1)
            variant_name = m.group(2)
            args_text = m.group(3)
            if enum_name in enum_types and variant_name in enum_types[enum_name]:
                payload_type = enum_types[enum_name][variant_name]
                args = [a for a in parse_arguments(args_text) if a != ""]
                if payload_type is None:
                    if len(args) != 0:
                        errors.append(f"Variant '{variant_name}' of enum '{enum_name}' does not take a payload")
                    return enum_name
                else:
                    if len(args) != 1:
                        errors.append(f"Variant '{variant_name}' of enum '{enum_name}' requires 1 argument of type {payload_type}")
                        return enum_name
                    arg_type = infer_expr_type(args[0], local_vars, func_types)
                    if arg_type and arg_type != payload_type:
                        errors.append(f"Cannot pass {arg_type} to variant '{variant_name}' of enum '{enum_name}' (expects {payload_type})")
                    return enum_name
            # fallthrough if not a known enum variant; treat as unknown later

        # Unqualified variant constructor: Variant(...) where variant belongs to exactly one enum
        m2 = re.match(r'^([A-Za-z_]\w*)\s*\((.*)\)$', expr)
        if m2:
            name = m2.group(1)
            args_text = m2.group(2)
            # Skip known functions, struct/enum type constructors
            if name not in func_types and name not in struct_types and name not in enum_types and name[0].isupper():
                candidates = [en for en, variants in enum_types.items() if name in variants]
                if len(candidates) == 1:
                    enum_name = candidates[0]
                    variant_name = name
                    payload_type = enum_types[enum_name][variant_name]
                    args = [a for a in parse_arguments(args_text) if a != ""]
                    if payload_type is None:
                        if len(args) != 0:
                            errors.append(f"Variant '{variant_name}' of enum '{enum_name}' does not take a payload")
                        return enum_name
                    else:
                        if len(args) != 1:
                            errors.append(f"Variant '{variant_name}' of enum '{enum_name}' requires 1 argument of type {payload_type}")
                            return enum_name
                        arg_type = infer_expr_type(args[0], local_vars, func_types)
                        if arg_type and arg_type != payload_type:
                            errors.append(f"Cannot pass {arg_type} to variant '{variant_name}' of enum '{enum_name}' (expects {payload_type})")
                        return enum_name

        # Function call or constructor
        func_call_match = re.match(r'^([A-Za-z_]\w*)\s*\(.*\)$', expr)
        if func_call_match:
            func_name = func_call_match.group(1)
            if func_name in func_types:
                return func_types[func_name]
            # Check if this is a struct constructor
            elif func_name in struct_types:
                return func_name  # Return the struct type name
            # Check if this is an enum constructor (simplified)
            elif func_name in enum_types:
                return func_name  # Return the enum type name
            else:
                errors.append(f"Undefined function '{func_name}'")
                return None
        
        # Binary operations
        expr_with_spaces = f" {expr} "
        
        # Check for 'plus' operation
        if " plus " in expr_with_spaces:
            parts = expr_with_spaces.split(" plus ", 1)
            if len(parts) == 2:
                left_type = infer_expr_type(parts[0].strip(), local_vars, func_types)
                right_type = infer_expr_type(parts[1].strip(), local_vars, func_types)
                
                if left_type and right_type:
                    if left_type == right_type and left_type in ("Number", "Decimal", "Text"):
                        return left_type
                    else:
                        errors.append(f"Cannot apply 'plus' to {left_type} and {right_type}")
                        return None
        
        # Comparison operations return Boolean
        for op in [" is less than ", " is greater than ", " is equal to ", " is not equal to "]:
            if op in expr_with_spaces:
                return "Boolean"
        
        return None
    
    # Check all nodes
    for node in ast.body:
        check_node(node)
    
    return len(errors) == 0, errors

def compile_file(src_path, out_c_path):
    with open(src_path, "r", encoding="utf-8") as f:
        src = f.read()
    toks = lex(src)
    # Convert tabs to spaces check and enforce 4-space indents
    for tk in toks:
        if tk.kind == "NEWLINE":
            continue
        if tk.indent % 4 != 0:
            raise SystemExit(f"Indentation must be multiples of 4 spaces (line {tk.line})")
    ast = Parser(toks).parse()

    # Type checking pass - inline implementation to avoid import issues
    success, errors = type_check_ast(ast)
    if not success:
        expert = os.environ.get("FAIRBEAR_ERROR_MODE", "").lower() == "expert"

        def code_for(msg: str) -> str:
            # Map common diagnostics to stable error codes
            if msg.startswith("Undefined variable"):
                return "E0001"
            if msg.startswith("Cannot assign ") and " in variable " in msg:
                return "E0002"
            if msg.startswith("Cannot assign ") and " in assignment to " in msg:
                return "E0003"
            if msg.startswith("Field '") and " does not exist in struct " in msg:
                return "E0004"
            if msg.startswith("Variable '") and " is not a struct type" in msg:
                return "E0005"
            if msg.startswith("Condition must be Boolean"):
                return "E0006"
            if msg.startswith("While condition must be Boolean"):
                return "E0007"
            if msg.startswith("Match statement is not exhaustive"):
                return "E0101"
            if msg.startswith("Match statement has unnecessary 'otherwise'"):
                return "W0102"
            if msg.startswith("Cannot bind payload for tag-only variant"):
                return "E0103"
            if msg.startswith("Variant '") and " does not take a payload" in msg:
                return "E0104"
            if msg.startswith("Variant '") and " requires 1 argument of type " in msg:
                return "E0105"
            if msg.startswith("Cannot pass ") and " to variant '" in msg:
                return "E0106"
            if msg.startswith("Undefined function '"):
                return "E0201"
            return "E9999"

        print(f"Type checking failed for {src_path}:", file=sys.stderr)
        for error in errors:
            if expert:
                code = code_for(error)
                print(f"  [{code}] {error}", file=sys.stderr)
            else:
                print(f"  {error}", file=sys.stderr)
        raise SystemExit(1)

    out: List[str] = []
    out.append('#include "runtime.h"')
    out.append('')
    sym = {}
    
    # First pass: process struct and enum definitions to populate symbol table
    for node in ast.body:
        if isinstance(node, StructDef):
            emit_stmt(out, node, sym)
        elif isinstance(node, EnumDef):
            emit_stmt(out, node, sym)
    
    # Second pass: process all other statements
    for node in ast.body:
        if not isinstance(node, (StructDef, EnumDef)):
            emit_stmt(out, node, sym)

    with open(out_c_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))

def main():
    if len(sys.argv) < 2:
        print("Usage: fairbearc.py <source.farrin> [out.c]")
        sys.exit(1)
    src = sys.argv[1]
    outc = sys.argv[2] if len(sys.argv) >= 3 else (os.path.splitext(src)[0] + ".c")
    compile_file(src, outc)
    print(outc)

if __name__ == "__main__":
    main()
