# Fairbear Programming Language

Fairbear is a new programming language with English-like syntax that compiles to C. This implementation includes a complete tokenizer, parser, AST, type checker, and C code generator with recent major improvements across enums and pattern matching.

## 🚀 Current Status: FUNCTIONAL ✅

Fairbear compiles and runs programs and has a comprehensive test suite.

- Test pass rate: 100% (26/26 tests passing)

## Features

### Core Language Features
- Deterministic, extensible parser with clear diagnostics
- AST-based codegen to C with robust translation
- Type checker with scope analysis and type inference
- Cross-platform build system and CLI
- Comprehensive positive and negative test suites

### Recent Major Improvements ✨
- ✅ Fixed switch case labels: proper C enum constants instead of comments
- ✅ Fixed string concatenation: C-compatible `aurora_concat_text()` calls
- ✅ Fixed array element access: correct retrieval for custom types
- ✅ Enhanced enum handling: proper C tagged union syntax
- ✅ Enum payload constructors: `Enum.Variant(expr)` and unqualified `Variant(expr)` (when unambiguous)
- ✅ Match payload binding: `when Variant(name):` binds payload in the case body
- ✅ Improved type inference: better print routing and expression types
- ✅ New tests: enum constructors, match payload binding; refined negative tests

### Syntax Support
- Program entry: `program:`, function definitions with `->`
- Variables: `let`, `set`
- Control flow: `if / else if / else`, `while`
- Jumps: `label`, `go to`, `return` (temporary)
- Output: `print`, `print without newline`
- Data types: `structure`, `enum`, arrays (`list of Type`)
- Pattern matching: `match / when / otherwise` with payload binding (single binder)

### Data Types
- Primitive types: `Number` (i64), `Decimal` (f64), `Text` (UTF-8), `Boolean`
- Arrays: `[1, 2, 3]`, `["hello", "world"]`, `[true, false]` with type-safe ops
- Structures: product types with named fields and constructors
- Enums: sum types with tagged unions and constructors
- Pattern matching: by discriminant with optional payload binding

### Array Operations
- Array literals and dynamic operations: `add value to array`, `length of array`
- Indexing: `array[index]`, `set array[index] to value`
- For-each loops: `for each item in array:` with element type inference

### Example: Structures
```fairbear
structure Person:
    name as Text
    age as Number

program:
    let john be a Person = Person("John", 30)
    print john.name
```

### Example: Enums and Basic Pattern Matching
```fairbear
enum Status:
    Success
    Error

program:
    let result be a Status = Status.Success
    match result:
        when Success:
            print "Operation succeeded"
        when Error:
            print "Operation failed"
```

### Example: Enum Constructors
```fairbear
enum Result:
    Success(Text)
    Error(Text)

program:
    # Unqualified (unambiguous) single-arg constructor
    let a be a Result = Success("ok")
    # Qualified constructor
    let b be a Result = Result.Error("E")
```

### Example: Match Payload Binding
```fairbear
enum Message:
    Text(Text)
    Number(Number)
    Empty

program:
    let m be a Message = Text("hi")
    match m:
        when Text(s):
            print s     # "hi"
        when Number(n):
            print n
        when Empty:
            print "empty"

    set m to Number(42)
    match m:
        when Text(s):
            print s
        when Number(n):
            print n     # 42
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

## 🎮 Quick Start

### Using the CLI (recommended)
```bash
# Create a new project
python aur.py new demo
cd demo

# Show version
python ../aur.py version

# Build and run the sample program
python ../aur.py run src/main.farrin

# Format (idempotent) or check in CI
python ../aur.py fmt .           # writes changes
python ../aur.py fmt . --check   # no writes, exit non-zero if changes needed

# Run the test suite (from repo root)
cd ..
python aur.py test

# Start the language server (experimental)
python aur.py langserver
```

#### Expert diagnostics (--expert)
- Default mode prints teaching-first messages.
- Use --expert to include stable error codes (see docs/error-codes.md).

Examples:
```bash
# Check with expert diagnostics
python aur.py check --expert tests/neg/match_exhaustiveness.farrin

# Build with expert diagnostics
python aur.py build --expert examples/hello.farrin

# Run with expert diagnostics
python aur.py run --expert examples/hello.farrin
```

#### Optional: Pretty-print enum tags
- By default, enums print their numeric discriminant (tag).
- To print human-readable variant names, set a C define at build/run time.

Unix/macOS:
```bash
AUR_CFLAGS="-DFAIRBEAR_ENUM_PRETTY=1" python ../aur.py run src/main.farrin
```

Windows PowerShell:
```powershell
$env:AUR_CFLAGS="-DFAIRBEAR_ENUM_PRETTY=1"; python ..\aur.py run src\main.farrin
```

Windows cmd.exe:
```bat
set AUR_CFLAGS=-DFAIRBEAR_ENUM_PRETTY=1 && python ..\aur.py run src\main.farrin
```

### Direct Compiler Usage
```bash
# Compile Fairbear source to C
python fairbearc.py <source.farrin> [output.c]

# Compile C to executable
gcc -std=c11 -O2 <output.c> runtime.c -o <program.exe>

# Run your Fairbear program
./<program.exe>
```

## Testing
Run the comprehensive test suite:
```bash
python aur.py test
# or
python run_tests.py
```
Current Status: 26/26 tests passing (100% success rate)
- Positive tests: structures, enums, arrays, pattern matching, constructors
- Negative tests: diagnostics for invalid operator usage, invalid structures, non-boolean conditions, type mismatches, undefined variables, match exhaustiveness, tag-only binding error

### Example: Field Access
```fairbear
structure Point:
    x as Number
    y as Number

program:
    let p be a Point = Point(10, 20)
    print p.x    # 10
    print p.y    # 20
```

### Example: Arrays and For-Each Loops
```fairbear
program:
    # Create arrays of different types
    let numbers be a list of Number = [1, 2, 3, 4, 5]
    let languages be a list of Text = ["Fairbear", "Python", "C"]
    let flags be a list of Boolean = [true, false, true]
    
    # For-each loops
    print "Numbers:"
    for each num in numbers:
        print num
    
    print "Languages:"
    for each lang in languages:
        print lang
    
    # Dynamic array operations
    add 6 to numbers
    print "Array length: "
    print length of numbers    # 6
    
    # Array indexing
    print numbers[0]           # 1
    set numbers[0] to 10
    print numbers[0]           # 10
```

## Try the Showcase Demo
Experience the features with our comprehensive demo:
```bash
python fairbearc.py examples/showcase_demo.farrin showcase_demo.c
gcc -std=c11 -O2 -I. showcase_demo.c runtime.c -o showcase_demo.exe
./showcase_demo.exe
```

## Roadmap
- ✅ Milestone 0: Stabilize & CI
- ✅ Milestone 1: Type Checker (Core)
- ✅ Milestone 2: Data Types v1 (Arrays, Records, Enums)
- ✅ Milestone 3: Field access and constructor syntax
- ✅ Milestone 4: Pattern matching + exhaustiveness
- ✅ Milestone 4.6: Enum payload constructors + match payload binding (single-binder)
- 📋 Future: Advanced pattern matching, modules, ownership/borrowing, enum pretty printing
