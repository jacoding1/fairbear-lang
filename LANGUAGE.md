# The Fairbear Language

Everything Fairbear can do, one idea at a time. Every example on this page
really runs (the test suite checks them). Try them with `fairbear run`.

---

## 1. Printing

```fairbear
print "Hello, world!"
print 2 + 3
print                                  # an empty line
print without newline "No line break "
print "after this"
```

## 2. Variables

A variable is a named box for a value. Make it with `let`, change it with `set`.

```fairbear
let score = 0
let name be "Ada"                      # `be` and `=` mean the same thing
set score to score + 10
increase score by 5
decrease score                         # by 1
score = 100                            # short form of `set`
```

You can say the type if you like. Fairbear usually works it out by itself:

```fairbear
let lives be a Number = 3
let empty_names be a list of Text = []   # empty lists need a type
```

## 3. Kinds of values (types)

| Type | Examples | Notes |
|---|---|---|
| `Number` | `42`, `-7`, `1_000_000` | whole numbers |
| `Decimal` | `3.14`, `0.5` | numbers with a fractional part |
| `Text` | `"hello"`, `'hi'` | words and sentences |
| `Boolean` | `true`, `false` | yes/no |
| `list of T` | `[1, 2, 3]` | many values of the same type |
| your own | `Point(1, 2)`, `Circle(2.0)` | see structures and enums |

A `Number` fits wherever a `Decimal` is needed. Going the other way, you
choose how to round: `round(x)`, `floor(x)` or `ceiling(x)`.

## 4. Math

| Write | Or | Meaning |
|---|---|---|
| `a + b` | `a plus b` | add |
| `a - b` | `a minus b` | subtract |
| `a * b` | `a times b` | multiply |
| `a / b` | `a divided by b` | divide (always gives a Decimal: `7 / 2` is `3.5`) |
| `a mod b` | | remainder (`10 mod 3` is `1`) |

Brackets work as usual: `(2 + 3) * 4`. Dividing by zero, or a whole number
growing past 9223372036854775807, stops the program with a clear message
instead of giving a wrong answer.

## 5. Text

```fairbear
let name = "Ada"
let age = 36
print "Hello, {name}! Next year you'll be {age + 1}."   # anything can go in { }
print "Hi " + name                                      # + joins text (and turns numbers into text)
print length of name          # 3
print name[1]                 # "A" (letters count from 1)
print "{{braces}}"            # to show a real { or }, write it twice
```

Escapes: `\n` new line, `\t` tab, `\"` quote, `\\` backslash.

## 6. Asking the user

```fairbear
let name = ask "What is your name?"
let age = ask number "How old are you?"        # keeps asking until it gets a whole number
let height = ask decimal "How tall are you?"
let pet = ask "What is {name}'s pet called?"    # build a prompt with { }
```

The prompt can be any Text value, like `ask question.text`.

## 7. Making decisions

```fairbear
let score = 7
if score is 10:
    print "Perfect!"
else if score is at least 5:
    print "Good"
else:
    print "Keep trying"
```

Comparisons:

| Words | Symbol |
|---|---|
| `is`, `is equal to` | `==` |
| `is not`, `is not equal to` | `!=` |
| `is less than`, `is smaller than`, `is fewer than` | `<` |
| `is greater than`, `is more than`, `is bigger than` | `>` |
| `is at most`, `is less than or equal to` | `<=` |
| `is at least`, `is greater than or equal to` | `>=` |
| `contains` | is it in the list / text? |

Combine them with `and`, `or`, `not`:

```fairbear
let age = 15
let shopping = ["eggs", "bread"]
if age is at least 13 and age is less than 20:
    print "teenager"
if not (shopping contains "milk"):
    print "buy milk"
```

Blocks are shown by **indenting** (4 spaces is recommended). A line that
starts a block ends with `:`.

## 8. Loops

```fairbear
repeat 3 times:
    print "hip hip hooray"

for i from 1 to 10:
    print i

for i from 10 down to 1:
    print i

for each name in ["Ann", "Bo", "Cy"]:
    print "Hi {name}"

for each letter in "hello":
    print letter

let lives = 3
while lives is greater than 0:
    decrease lives

repeat forever:
    let answer = ask "Type quit to stop:"
    if answer is "quit":
        stop                  # leave the loop
    if answer is "":
        skip                  # go to the next round
    print "You said {answer}"
```

## 9. Lists

```fairbear
let scores = [90, 72, 85]
print scores[1]               # 90 (the first item is item 1)
set scores[2] to 75
add 100 to scores
remove item 1 from scores     # by position
remove 75 from scores         # by value (the first match)
sort scores
reverse scores
print length of scores
print scores contains 100
let more = scores + [1, 2]    # join lists
```

Asking for an item that doesn't exist stops with a message like
`You asked for item 5, but the list only has 3 items.`

**Copies are copies.** After `let b = a`, changing `b` never changes `a`.
The same goes for lists passed into functions, and for structures.

## 10. Functions

```fairbear
function greet(name as Text):
    print "Hello, {name}!"

function square(n as Number) -> Number:
    return n * n

function average(xs as list of Number) gives Decimal:   # `gives` = `->`
    let total = 0
    for each x in xs:
        increase total by x
    return total / length of xs

greet("Bear")
print square(7)
```

- Inputs always say their type: `name as Text`.
- If a function gives something back, write the type after `->` (or `gives`).
  Fairbear checks that every path ends with `return`.
- Functions can call themselves (recursion).
- A function only sees its own inputs and variables, so pass in what it needs.
- In the main program, `return` ends the program early.

## 11. Structures: your own types

```fairbear
structure Pet:
    name as Text
    age as Number
    tricks as list of Text

let rex = Pet("Rex", 3, ["sit"])       # values in the same order as the fields
print rex.name
set rex.age to 4
add "roll over" to rex.tricks
print rex          # Pet(name: "Rex", age: 4, tricks: ["sit", "roll over"])

let blank be a Pet                     # every field starts empty: "", 0, []
```

## 12. Enums and match: one of several kinds

```fairbear
enum Shape:
    Circle(Decimal)
    Rectangle(Decimal, Decimal)
    Dot

function area(s as Shape) -> Decimal:
    match s:
        when Circle(radius):
            return 3.14159 * radius * radius
        when Rectangle(w, h):
            return w * h
        when Dot:
            return 0

print area(Circle(2.0))
print area(Shape.Dot)                  # Enum.Variant also works
```

Fairbear checks that a `match` handles **every** variant. If you don't want
to list them all, add `otherwise:`.

`match` also works on numbers, text and booleans. Those need `otherwise:`:

```fairbear
match ask "Continue?":
    when "yes":
        print "Great"
    when "no":
        print "Bye"
    otherwise:
        print "Please say yes or no"
```

## 13. Built-in functions

| Function | Gives back |
|---|---|
| `round(x)`, `floor(x)`, `ceiling(x)` | a whole Number |
| `abs(x)` | the number without its sign |
| `sqrt(x)` | the square root (Decimal) |
| `min(a, b)`, `max(a, b)` | the smaller / bigger number |
| `power(a, b)` | `a` to the power `b` |
| `to_number(text)`, `to_decimal(x)`, `to_text(x)` | conversions |
| `uppercase(t)`, `lowercase(t)`, `trim(t)` | changed text |
| `split(text, ",")` | a list of Text |
| `join(list, ", ")` | one Text |
| `decimals(x, 2)` | Text with exactly 2 decimal places: `decimals(3.5, 2)` is `"3.50"` (halves round up, like `round`) |
| `random number from 1 to 6` | a random whole Number |

Set the environment variable `FAIRBEAR_SEED` to get the same "random"
numbers every run, which is useful for tests.

## 14. Comments

```fairbear
# Anything after a # is a note for humans.
print "hi"   # notes can go at the end of a line too
```

## 15. Splitting a program into files

Put functions, structures and enums in their own file, then `use` that file
at the top of your program:

```text
# toolbox/quiz.farrin
structure Question:
    text as Text
    answer as Text

function grade(score as Number, total as Number) -> Text:
    ...
```

```text
# main.farrin
use "toolbox/quiz"            # ".farrin" is optional

let q = Question("What does a cow say?", "moo")
```

- The path is relative to the file that says `use`.
- A used file holds only definitions (no loose instructions) and can `use`
  other files. Each file is loaded once, even if files use each other.
- Errors point to the right file, e.g. `Oops! toolbox/quiz.farrin, line 9: ...`
- See `examples/11_animal_quiz.farrin`.

## 16. Program layout

Write instructions at the top level, like every example above. For
compatibility with older Fairbear code, you can also put them inside a
`program:` block. Functions, structures and enums can go anywhere at the top
level, before or after the code that uses them.

## Reserved words

These can't be used as names:
`let set be to if else while for each in repeat function program return print
structure enum match when otherwise and or not is true false plus minus times
divided by mod stop skip of as from ask use`
