---
paths:
  - "**/*.py"
  - "pyproject.toml"
  - "uv.lock"
---

# Python tooling

- The package is `infra`. Never name a module `platform` (shadows the standard library).
- `mypy --strict` clean. A `# type: ignore[code]` needs a one-line reason on the same line.
- `ruff format` and `ruff check` clean; line length 100.
- Add dependencies with `uv add` (`--group test|dev` when not runtime) and commit `uv.lock`. Never `pip install`.
