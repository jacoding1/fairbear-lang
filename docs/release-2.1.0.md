# Fairbear 2.1.0 — write a program, then check your work

You can now put small tests next to your code. They stay out of the way when you run your program.

```fairbear
structure Pet:
    name as Text
    age as Number

let dog = Pet(age: 3, name: "Rex")
print dog.name, "is", dog.age

test "A new pet starts at zero":
    expect Pet(name: "Milo").age is 0
```

Save this as `pets.farrin`. Run `fairbear run pets.farrin` to see `Rex is 3`.
Try `fairbear test pets.farrin`, then change the expected age to 5 and run the test again.
Use `fairbear fmt --check pets.farrin` to check formatting or `fairbear fmt pets.farrin` to update the file.

Also new since 2.0: dictionaries, easier empty lists, `try` / `if it fails`, file and time tools,
text search and replacement, numbered loops, and fixes for Windows and memory safety.

## Install

Download both attachments. In your downloads folder run:

```sh
python -m pip install --upgrade fairbear-2.1.0-py3-none-any.whl
code --install-extension fairbear-0.4.0.vsix
```

Use `python3` in place of `python` if needed. You can also choose **Extensions: Install from VSIX** in VS Code.

For contributors: the compiler's own test suite is now `fairbear self-test` from a source checkout.
