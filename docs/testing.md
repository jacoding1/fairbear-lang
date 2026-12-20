# Testing Fairbear programs

Put a named test at the left edge of a `.farrin` file. Indent its instructions just like a function. Save this as `adding.farrin`:

```farrin
function double(n as Number) -> Number:
    return n + n

test "double a number":
    let total = double(3)
    expect total is 6
    expect total > 0

test "double zero":
    expect double(0) is 0
```

Run `fairbear test adding.farrin`. You should see both names marked `PASS` and `2 passed, 0 failed`. From a source checkout, use `python3 fairbear.py` in place of `fairbear`.

`expect` needs a true-or-false expression. For equality, put the result on the left and the value you wanted on the right. Change `6` to `5` above and the failure will include the line number and `Expected: 5; actual: 6`. Both expressions run only once. An unhandled failure stops that test, not the remaining tests.

## What runs

- `fairbear test` looks in the current folder. `fairbear test adding.farrin more_tests/` accepts several files and folders, looking recursively for `.farrin` files with test blocks and skipping hidden entries. Tests in files brought in by `use` run once, even if also selected directly.
- The default is the built-in interpreter. `fairbear test --interpret adding.farrin` selects it explicitly. `fairbear test --native adding.farrin` needs a C compiler and runs each test as a separate compiled program.
- Each test starts with fresh variables. It can call functions but cannot see variables from the main program or another test. File writes and other external effects are **not** rolled back.
- `fairbear test` does not execute the main program. `fairbear run` and `fairbear build` check test code but do not execute it. A file containing only tests is valid.
- The command returns a nonzero status for failures, invalid input or no tests found. Fix syntax and type errors before running the tests in that file.