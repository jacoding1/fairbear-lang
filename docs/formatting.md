# Formatting Fairbear code

Run `fairbear fmt main.farrin` to tidy one file in place. Give several files or folders together, or run `fairbear fmt` to start in the current folder. Folder searches include nested `.farrin` files but skip hidden entries and symbolic links.

Use `fairbear fmt --check` to list files that would change without writing. It returns 1 if any file needs formatting. Both modes return 1 on errors and 0 on success. Other valid files are still processed after an error.

For example, `let  scores=[1,2+3]` becomes `let scores = [1, 2 + 3]`. Blocks and bracket continuations use four spaces per level. The formatter keeps comments, literal spelling (including interpolations), UTF-8 BOM and CRLF style. It parses each file and compares tokens before replacing it. Use `fairbear check` separately to check types and imports.
