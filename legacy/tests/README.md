# Fairbear Test Suite

This directory contains the test suite for the Fairbear programming language.

## Structure

- `*.farrin` - Fairbear source files for testing
- `*.out` - Expected output files for positive tests
- `neg/` - Negative tests (type checker and semantic errors)

## Running Tests

From the project root, run:

```bash
python run_tests.py
```

This will:
1. Compile each `.farrin` file in the tests directory
2. Execute the resulting binary
3. Compare the output with the corresponding `.out` file
4. Report PASS/FAIL for each test

## Current Tests

### Positive Tests
- `hello.farrin` - Basic "Hello, World!" program
- `fib.farrin` - Fibonacci sequence calculation
- `control.farrin` - Control flow (if/else, while, goto/label)
- `print_types.farrin` - Type-aware printing (Number, Decimal, Text)
- `guess_demo.farrin` - Function calls and return values

### Test Requirements

Each positive test must have:
- A `.farrin` source file
- A corresponding `.out` file with expected output
- The test should compile without errors
- The output should match exactly (including whitespace and newlines)

## Adding New Tests

1. Create a new `.farrin` file in this directory
2. Create a corresponding `.out` file with the expected output
3. Run `python run_tests.py` to verify the test passes
4. Commit both files

## Negative Tests

The `neg/` directory contains negative tests that should fail compilation:
- Type errors
- Syntax errors
- Semantic errors

Each negative test has:
- A `.farrin` file that should fail to compile
- A `.err` file with an expected error message substring (matched as contains)

## Platform Compatibility

Tests are designed to work on:
- Windows (using cl.exe, gcc, or clang)
- Linux (using gcc or clang)
- macOS (using clang or gcc)

The test runner automatically detects the available compiler and uses appropriate flags.
