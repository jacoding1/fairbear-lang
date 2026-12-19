# Fairbear Design Principles

Fairbear is built on these guiding principles:

## Accessibility First
Plain-English syntax for those who find math-heavy languages difficult. Every feature must be approachable to new learners.

## Context-Aware Keywords
Keywords are **minimal core + feature libraries**. Example: `route` only exists if `use feature Web.route` is imported.

## Self-Documenting Code
- Functions must declare **effects** (`pure`, `reads`, `mutates`).
- Code is structured into **logical blocks** (setup, process, cleanup).
- Side effects must be explicit.

## Deprecation & Codemods
- Every deprecated feature comes with an **auto-refactor tool**.
- Example: `goto` → codemod rewrites to `while` loop where safe.

## Tooling Promise
Fairbear ships with **one official toolchain** (aur CLI):
- `aur fmt` — one-true formatter (English ↔ symbols)
- `aur test` — built-in test runner
- `aur langserver` — minimal LSP day one
- `aur lint` & `aur fix` — deterministic codemods
- `aur doc` — self-documenting code output

## Developer Ergonomics
- Teaching-oriented errors by default
- Expert mode toggle for pros
- Meaningful error codes with hints
- Editor integration via LSP
