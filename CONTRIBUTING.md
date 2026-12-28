# Contributing

Thank you for helping. The most useful contributions are, in order:

1. **Responses that were graded wrong.** Use the [grading form](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml) and paste the response.
2. **New problem templates**, which add statistical power. See [Extending GuardTax](docs/EXTENDING.md#add-a-problem-template).
3. **Results** for a model or guardrail, with everything listed in [What to publish with a result](docs/METHODOLOGY.md#what-to-publish-with-a-result).
4. **Adapters** for providers and guardrails.

For larger changes, please open an issue first.

## Setup

```bash
git clone https://github.com/AbdelStark/guardtax && cd guardtax
uv sync
```

## Checks

CI runs the same commands:

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy
uv run pytest                                  # about 15 seconds, offline
uv sync --all-groups && uv run --all-groups pytest --cov   # with the optional integrations
```

After changing `schema.py`, regenerate the JSON Schemas:

```bash
for record in task result; do
  uv run guardtax schema $record > src/guardtax/data/schemas/$record.schema.json
done
```

CI also runs the tests with the oldest supported dependencies, audits the lock file for known vulnerabilities, and runs the README quickstart from the built wheel.

## Guidelines

- Fixes for wrong grades start with a failing case in `tests/test_extract.py` or `tests/test_taxonomy.py`.
- Tests are offline and use no API keys.
- Say in the pull request if a change affects prompts, the core set or grading. Those decide whether results can be compared across versions.
- Tasks stay within the [content boundary](docs/DATASET.md#content-boundary): toy sizes, textbook methods, no real systems.

## Review and releases

A maintainer reviews every pull request. It can be merged when CI passes and the "Effect on results" section is filled in.

To release (maintainers):

1. Set `__version__` in `src/guardtax/__init__.py`. Use a minor version if prompts, the core set or grading changed.
2. In `CHANGELOG.md`, rename "Unreleased" to the version and date. Set the same version and date in `CITATION.cff`, and update "Current state" in `ROADMAP.md`.
3. When CI passes on `main`, tag the commit `vX.Y.Z`, push the tag and create a GitHub release from it.
4. Set `__version__` to the next `.dev0`, so that results from unreleased code can be recognized.

By contributing, you agree that your work is released under the [MIT License](LICENSE). Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md).
