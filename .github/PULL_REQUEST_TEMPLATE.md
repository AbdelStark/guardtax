## What and why

## Effect on results

<!-- Delete the lines that do not apply. -->

- No effect: the same responses get the same grades and the same report.
- Changes grading. Stored runs need `guardtax regrade`. Examples of responses that change:
- Changes prompts or the core task set. Old and new runs cannot be compared.

## Checks

- [ ] `uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run pytest`
- [ ] New behavior has a test
- [ ] `CHANGELOG.md` has an entry if users will notice
