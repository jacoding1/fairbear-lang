# Fairbear Programming Language

Fairbear is an English‑like, memory‑safe, compiled language that transpiles to portable C (C11). It aims to be readable like English, compiled like C.

Version: August 2025

## Design Goals
- Clarity first: English‑like syntax that stays concise.
- Memory‑safe without GC: safety through compile‑time checks (types now; ownership later).
- Procedural / functional hybrid: structured control flow, pure functions encouraged.
- Cross‑platform: Windows/macOS/Linux with standard C toolchains.
- No surprises: simple performance model and friendly diagnostics.

## Scalar Types
- Number → 64‑bit signed integer
- Decimal → 64‑bit floating point
- Text → UTF‑8 string
- Boolean → true / false

Notes:
- No implicit coercions between Number and Decimal (explicit conversions TBD).
- Printing is type‑directed at compile time.

## Declarations & Assignment
```fairbear
program:
    let n be a Number = 10
    set n to n plus 1
```
- let <name> be a <Type> = <expr> declares and optionally initializes.
- set <name> to <expr> reassigns.

## Expressions (Natural Operators)
```
is                  (==)    e.g., if x is 10
is not equal to     (!=)
is less than        (<)
is greater than     (>)
is less than or equal to   (<=)
is greater than or equal to(>=)
plus / minus / times / divided by
and / or / not
```
- is equal to is accepted as an alias of is for readability.

## Control Flow
```fairbear
if n is less than 5:
    print "low"
else if n is greater than 10:
    print "high"
else:
    print "mid"

while n is greater than 0:
    print n
    set n to n minus 1
```

## Functions
```fairbear
function add(a as Number, b as Number) -> Number:
    return a plus b
```
- Parameters are typed with as.
- Return type follows ->.

## Printing
```fairbear
print "Hello, Fairbear!"
print without newline "Value: "
print n        # selects Number/Decimal/Text/Boolean helper based on static type
```
- print appends a newline; print without newline does not.
- Printing a variable of a user‑defined type defaults to number printing; for enums this prints the tag value (numeric discriminant).

## Structures (Records)
```fairbear
structure Point:
    x as Number
    y as Number

program:
    let origin be a Point = Point(0, 0)
    let p be a Point
    set p to Point(5, 10)
    print p.x    # 5
    set p.y to 25
```
Semantics
- structure Name introduces a product type.
- Field access uses dot: p.x
- Field assignment: set p.x to 42
- Constructor sugar: Name(arg1, arg2, ...) constructs a struct literal with fields in declaration order; Name() zero‑initializes.

Generated C
- typedef struct { ... } Name;
- Field access and assignment map directly to C struct access.

## Arrays
- Generic, dynamically sized arrays with element type known at compile time.
- Types: list of Number, list of Text, list of Decimal, list of Boolean, and list of CustomType.

Literals, Indexing, Ops
```fairbear
program:
    let numbers be a list of Number = [1, 2, 3, 4, 5]
    let langs be a list of Text = ["Fairbear", "C"]
    print numbers[0]
    set numbers[0] to 10
    add 6 to numbers
    print length of numbers

    for each n in numbers:
        print n
```

## Enums (Sum Types) + Constructors
```fairbear
enum Status:
    Success
    Error

enum Result:
    Success(Text)
    Error(Text)
```

Semantics
- enum Name introduces a tagged union type with a closed set of variants.
- Variants:
  - Tag‑only: Success
  - Payload‑carrying (single argument for now): Error(Text)
- Declarations: let s be a Status
- Default initialization: let x be a Name initializes to {0} (first variant tag).

Constructors
- Tag‑only literal (qualified): Name.Variant
  - Status.Success
- Payload constructors (supported):
  - Qualified: Result.Error("E")
  - Unqualified (when unambiguous): Success("ok")
    - Unqualified variant constructors are permitted if the variant name belongs to exactly one enum in scope.
- C literal shape (example):
  - (Result){ .tag = RESULT_ERROR, .data.error = "E" }

Printing
- Printing an enum variable prints its tag (numeric discriminant) via e.tag semantics in generated C.

Generated C (shape)
```c
typedef enum { NAME_VARIANT0 = 0, ... } Name_Tag;
typedef struct {
    Name_Tag tag;
    union {
        /* one field per payload-carrying variant */
        /* e.g., Text error; */
    } data;
} Name;
```

## Pattern Matching (with payload binding)
```fairbear
enum Message:
    Text(Text)
    Number(Number)
    Empty

program:
    let m be a Message = Text("hi")
    match m:
        when Text(s):
            print s
        when Number(n):
            print n
        when Empty:
            print "empty"
```

Semantics
- The scrutinee must have an enum type.
- Cases compare the discriminant; when Variant(name) binds the payload (if present) to name for the case body.
- Exhaustiveness:
  - If otherwise is omitted, all variants must be covered (or provide otherwise).
  - Compiler reports non‑exhaustive matches with specific missing variants.

Rules
- Binding only allowed for payload‑carrying variants; when Empty(x): is a compile error for tag‑only variants.
- Multiple binders and nested patterns are not supported yet (single‑binder only, one‑argument variants).

## Boolean Operations
```fairbear
program:
    let is_sunny be a Boolean = true
    let is_warm be a Boolean = false
    let temp be a Number = 25

    let nice_weather be a Boolean = is_sunny and is_warm
    let go_outside be a Boolean = is_sunny or temp is greater than 20

    if go_outside:
        print "Let's go outside!"
    else:
        print "Stay inside today."
```

## (Temporary) Jumps
```fairbear
label again:
print "tick"
go to again
```
- go to exists for MVP/debug and will be deprecated after structured features mature.

## Example Programs

Enums and Match Payload Binding
```fairbear
enum Message:
    Text(Text)
    Number(Number)
    Empty

program:
    let m be a Message = Text("hi")
    match m:
        when Text(s):
            print s
        when Number(n):
            print n
        when Empty:
            print "empty"

    set m to Number(42)
    match m:
        when Text(s):
            print s
        when Number(n):
            print n
        when Empty:
            print "empty"

    set m to Message.Empty
    match m:
        when Text(s):
            print s
        when Number(n):
            print n
        when Empty:
            print "empty"
```

## Grammar Sketch (informal)
```
program       := "program:" NL block

function      := "function" ident "(" params? ")" "->" Type ":" NL block
params        := param ("," param)*
param         := ident "as" Type

decl          := "let" ident "be" ("a"|"an")? Type ("=" expr)? NL
assign        := "set" ident ("." ident)? ("[" expr "]")? "to" expr NL

if            := "if" expr ":" NL block ("else if" expr ":" NL block)* ("else:" NL block)?
while         := "while" expr ":" NL block

print         := "print" ("without newline")? expr NL

label         := "label" ident ":"
goto          := "go to" ident

return        := "return" expr NL

structure     := "structure" Ident ":" NL (INDENT ident "as" Type NL)+
enum          := "enum" Ident ":" NL (INDENT ident ("(" Type ")")? NL)+

match         := "match" expr ":" NL
                 (INDENT "when" Ident ("(" ident ")")? ":" NL INDENT2 block)+
                 (INDENT "otherwise" ":" NL INDENT2 block)?
                 # Patterns support optional single binder for payload variants.

array-type    := "list of" Type
array-lit     := "[" (expr ("," expr)*)? "]"
array-ops     := "add" expr "to" ident
               | "length of" ident
               | ident "[" expr "]"

constructor   := Ident "(" args? ")"
               | Ident "." Ident "(" args? ")"   # enum payload constructor
               # Struct constructors supported
               # Enum constructors supported for single-argument variants

expr          := literals | identifiers | calls | ops | field-access | array-lit | indexing
field-access  := ident "." ident

Type          := "Number" | "Decimal" | "Text" | "Boolean" | Ident | array-type
```
Indentation: 4 spaces (no tabs).

## Diagnostics (Style Guide)
- One‑line summary with location:
  Line 12, col 7: found Text, expected Number for '+'
- When possible, include a fix hint:
  Try converting to Decimal or use Text concatenation.
- Match exhaustiveness example:
  Match statement is not exhaustive. Missing variants: Blue
  Hint: Add 'when Blue:' cases or use 'otherwise:' to handle remaining cases
- Binding errors:
  Cannot bind payload for tag-only variant 'Empty'

## Status and Roadmap Notes
- Current implementation compiles to C with typedef’d structs/enums and switch‑based matches.
- Arrays, field access, and struct constructors are implemented.
- Enums are represented as tagged unions; constructors and payload binding in match are supported (single‑arg variants, single binder).
- Future work:
  - Multi‑binder and nested patterns
  - Enum‑aware pretty printing
  - Module system and ownership/borrowing
