# The Fairbear Language

Everything Fairbear can do, one idea at a time. Every example on this page
really runs (the test suite checks them). Try them with `fairbear run`.

---

## 1. Printing

```fairbear
print "Hello, world!"
print 2 + 3
print                                  # an empty line
print "Your score is", 8 + 2      # Your score is 10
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
let empty_names be a list of Text = []
```

An empty list works out its type from how you use it later:

```fairbear
let names = []
add "Ann" to names       # now Fairbear knows: names is a list of Text
```

### Constants

Use `constant` when you want Fairbear to catch accidental changes. Give it a starting
value. Like `let`, the name belongs to the block where you made it.

```fairbear
constant MAX_LIVES = 3
let lives = MAX_LIVES
decrease lives by 1
print lives, MAX_LIVES
```

This prints `2 3`. Trying `set MAX_LIVES to 4` is a mistake even inside `try`:
Fairbear catches it before the program runs. This also protects items inside lists,
dictionary entries and structure fields. Make a changeable copy with `let` instead.
See `examples/17_trail_mix.farrin`.

### Optional hints

Run `fairbear check --warn my_file.farrin` for suggestions about unused values,
code that cannot run, `let` values you could make constant and unnecessary `otherwise`
blocks. A missing required match case is still an error. Start an intentionally unused
name with `_` to skip variable hints. Warnings do not stop your program.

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

## 9b. Dictionaries: look things up by name

A dictionary pairs each **key** with a **value**, like a real dictionary pairs
a word with its meaning.

```fairbear
let ages = {"Ann": 9, "Bo": 11}
print ages["Ann"]              # 9
set ages["Cy"] to 7            # add a new entry (or change one)
increase ages["Bo"] by 1
if ages has "Bo":
    remove "Bo" from ages
print length of ages           # 2
for each name in ages:         # in the order they were added
    print "{name} is {ages[name]}"
print keys(ages)               # ["Ann", "Cy"]
print values(ages)             # [9, 7]

let prices be a dictionary of Text to Decimal    # an empty one, with its type
```

Keys are Text or whole Numbers. Looking up a key that isn't there stops with
`There is no "Dan" in this dictionary.`, so check with `has` first. Like
lists, copies are copies.

Counting things is a classic use:

```fairbear
let counts = {}
for each word in split("the cat and the hat", " "):
    if counts has word:
        increase counts[word] by 1
    else:
        set counts[word] to 1
print counts        # {"the": 2, "cat": 1, "and": 1, "hat": 1}
```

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
let milo = Pet(age: 2, name: "Milo")   # named fields can be in any order
print milo.name, milo.tricks           # Milo []
```

Give all the values in order, or name each value you give. Omitted named fields
start with their usual defaults. Expressions run left to right as written.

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

## 12b. When something goes wrong: try / if it fails

Some things can go wrong while a program runs: the user types `abc` where a
number should go, a list doesn't have item 10, a key isn't in a dictionary.
Normally that stops the program with a message. To handle it yourself, put
the risky part in `try:` and say what to do in `if it fails:`.

```fairbear
let answer = "abc"
try:
    let age = to_number(answer)
    print "Next year you'll be {age + 1}"
if it fails:
    print "Hmm: {the problem}"        # Hmm: I can't turn "abc" into a whole Number.
```

* `the problem` is a Text saying what went wrong. It exists inside `if it fails:`.
* If anything in the `try:` part fails, Fairbear skips the rest of it and runs
  `if it fails:`. Changes made before the failure stay.
* Use `fail "message"` to report a problem of your own. It can be caught the
  same way, or it ends the program with your message:

```fairbear
function check_age(age as Number) -> Number:
    if age < 0:
        fail "An age can't be negative."
    return age

try:
    print check_age(-5)
if it fails:
    print the problem                 # An age can't be negative.
```

There is no way to ignore a problem silently: every `try:` must say what to do
`if it fails:`.

## 12c. Files, arguments and time

```fairbear
write_file("notes.txt", "Shopping:\n")          # replaces what was there
append_to_file("notes.txt", "milk\n")           # adds to the end
print read_file("notes.txt")                    # everything, as Text
for each line in read_lines("notes.txt"):       # one line at a time
    print "- {line}"
if file_exists("save.txt"):
    print "Welcome back!"
```

* Files are plain text (UTF-8). Files saved by Windows Notepad work too:
  Fairbear removes its invisible start marker and `\r\n` line endings.
* File names are relative to the folder you run the program from.
* A missing file is a problem you can catch with `try:`, like
  `I couldn't find the file "save.txt".`

| | |
|---|---|
| `arguments()` | the words typed after the program: `fairbear run greet.farrin Ann Bo` gives `["Ann", "Bo"]` |
| `today()` | the date, like `"2026-12-19"` |
| `time_now()` | the time, like `"14:05:09"` |
| `timer()` | seconds since the program started (a Decimal), for timing things |
| `exit(code)` | end the program right away; `0` means success, `1` to `255` mean something went wrong |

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
| `find(text, part)` | first matching position, or 0 if missing. An empty part matches at 1. |
| `starts_with(text, part)`, `ends_with(text, part)` | true or false |
| `replace(text, old, new)` | a copy with all non-overlapping matches changed, left to right. `old` cannot be empty. |
| `piece(text, start, count)` | up to `count` characters from `start`. Stops at the end; starting past it gives `""`. Use `start` ≥ 1 and `count` ≥ 0. |
| `characters(text)` | a list of single-character Text values |
| `split(text, ",")` | a list of Text |
| `join(list, ", ")` | one Text |
| `keys(d)`, `values(d)` | a list of a dictionary's keys / values |
| `rgb(r, g, b)` | a color as Text, like `"#ff8800"` |
| `decimals(x, 2)` | Text with exactly 2 decimal places: `decimals(3.5, 2)` is `"3.50"` (halves round up, like `round`) |
| `random number from 1 to 6` | a random whole Number |

Text searches match capital and small letters exactly. Positions count Unicode code points,
not bytes. Like `word[1]`, `find` and `piece` start counting at **1**. Add `at` to a
`for each` loop to get the position in a text, list, or dictionary (in key insertion order).

```fairbear
let title = "🐻 Camp"
print find(title, "C")            # 3
print piece(title, 3, 4)          # Camp
print replace(title, "Camp", "Club")
for each letter at position in title:
    print "{position}: {letter}"
```

Set the environment variable `FAIRBEAR_SEED` to get the same "random"
numbers every run, which is useful for tests.

## 14. Comments

```fairbear
# Anything after a # is a note for humans.
print "hi"   # notes can go at the end of a line too
```

## 15. Graphics and sound

Draw shapes, read the keyboard and mouse, and play sounds. A game is a loop
that draws a picture and then calls `next_frame()`:

```fairbear
window(800, 600, "My Game")          # optional: the first drawing opens 800 x 600

let x = 400
repeat forever:
    background("sky blue")
    circle(x, 300, 40, "orange")
    if key_down("right"):
        increase x by 5
    if key_down("left"):
        decrease x by 5
    next_frame()                     # show it, then wait for the next frame (60 per second)
```

Closing the window ends the program. A program that draws a picture
*without* a loop keeps it on screen until you close the window.

**Where things go:** `(0, 0)` is the **top-left** corner. `x` grows to the
right, `y` grows **downwards**.

| Drawing | |
|---|---|
| `background(color)` | fill the whole window |
| `circle(x, y, radius, color)` | a filled circle centered on x, y |
| `rectangle(x, y, width, height, color)` | a filled rectangle; x, y is the top-left corner |
| `line(x1, y1, x2, y2, color)` | a thin line |
| `triangle(x1, y1, x2, y2, x3, y3, color)` | a filled triangle |
| `write(text, x, y, size, color)` | text on the screen (size 8, 16, 24... looks crispest) |

**Colors** are names in quotes: `"red"`, `"orange"`, `"gold"`, `"sky blue"`,
`"dark green"`, `"navy"`, `"pink"`, `"purple"`, `"brown"`, `"gray"`... (30 in
all), a web color like `"#ff8800"`, or `rgb(255, 136, 0)`. Spaces and capitals
don't matter, and a misspelled color is caught before the program runs.

| Keyboard and mouse | |
|---|---|
| `key_down("left")` | true while the key is held |
| `key_pressed("space")` | true only in the frame the key went down, good for jumping and shooting |
| `mouse_x()`, `mouse_y()` | where the mouse is |
| `mouse_down()` | true while the button is held |
| `mouse_clicked()` | true only in the frame the button went down |

Keys: `"a"`...`"z"`, `"0"`...`"9"`, `"left"`, `"right"`, `"up"`, `"down"`,
`"space"`, `"enter"`, `"escape"`, `"shift"`.

| Sound and time | |
|---|---|
| `beep(frequency, seconds)` | a tone, like `beep(440, 0.5)` |
| `play_note("C4", seconds)` | a musical note: `"C4"` is middle C, also `"F#3"`, `"Bb5"` |
| `wait(seconds)` | pause |
| `distance(x1, y1, x2, y2)` | how far apart two points are (for "did they touch?") |

Sounds play in the background while your program keeps going:

```fairbear
for each note in ["C4", "C4", "G4", "G4", "A4", "A4", "G4"]:
    play_note(note, 0.25)
    wait(0.3)
```

See `examples/12_catch_the_stars.farrin`, `13_paint.farrin` and `14_piano.farrin`.

Graphics need the native build, so Fairbear needs a C compiler (the easiest
way: `python -m pip install ziglang`). Windows and Linux are supported. macOS
can't open windows yet.

## 16. Splitting a program into files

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

## 17. Program layout

Write instructions at the top level, like every example above. For
compatibility with older Fairbear code, you can also put them inside a
`program:` block. Functions, structures and enums can go anywhere at the top
level, before or after the code that uses them.

## Reserved words

These can't be used as names:
`let set be to if else while for each in repeat function program return print
structure enum match when otherwise and or not is true false plus minus times
divided by mod stop skip of as from ask use`
