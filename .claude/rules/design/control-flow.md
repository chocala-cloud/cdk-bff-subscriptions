---
paths:
  - "infra/**/*.py"
  - "tests/**/*.py"
  - "app.py"
  - "docs/**/*.md"
---

# Control flow: guard clauses, happy path, indentation

A function reads top to bottom. Its exits come first; the normal case comes last, at the left margin.

## Guard clauses

Validate and leave at the top. The normal case comes last and has no `else`.

```python
# ❌ the rule is buried one level deep
def __post_init__(self) -> None:
    if _EXPRESSION_ZONE_ID.fullmatch(self.zone_id):
        _require_domain(self.zone_name)
    else:
        raise ValueError(f"invalid hosted zone id {self.zone_id!r}")


# ✅ exit first, the rest at the margin
def __post_init__(self) -> None:
    if not _EXPRESSION_ZONE_ID.fullmatch(self.zone_id):
        raise ValueError(f"invalid hosted zone id {self.zone_id!r}")
    _require_domain(self.zone_name)
```

## Indentation

| Depth inside a function body | Status             |
| ---------------------------- | ------------------ |
| 1–2                          | target             |
| 3                            | only with a reason |
| 4+                           | not allowed        |

Enforced in `make check`: ruff `PLR1702` (more than 3 nested blocks), `C901` (cyclomatic complexity
over 10) and complexipy (cognitive complexity over 15, the threshold core-subscriptions uses with PMD).
They are the floor, not the target: depth 3 still needs a reason in review.

Extract a function **only when it names a step** (`_require_domain`), never to hide one
(`design/simplicity.md`).

## One concern per function

A validation function checks **one** thing. Three checks in one loop are three functions, or three
guard clauses in a row.

## Comprehensions and lambdas

- A comprehension has at most one `for` and one `if`. Nested comprehensions become a `for` loop.
- A comprehension or lambda never has side effects: no writes, no calls out, no `raise`.
- When the code has to raise, skip or count, write a plain `for` with `if`.
- One step per line, with named intermediate variables. If an expression needs a comment to be
  understood, it needs a variable name instead.

## Build a value once, where its inputs are known

A value used several times (a zone import, an ARN, a parameter path prefix) is built once, given a
name, and passed or referenced. Never rebuild it inside a loop or a helper that already had the
inputs available in its caller.
