# Contributing to GuardTax

Start with a [grading example](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml), a failing
offline test or a documentation correction. Share only the smallest public or synthetic example that demonstrates the
problem. Use [private disclosure](SECURITY.md) for security issues. Discuss a new study, template set or incompatible
interface in an issue before implementation.

## Setup

Install [uv](https://docs.astral.sh/uv/) and Python 3.11.5 or later. CI uses uv 0.14.0. Use a fresh checkout.

```bash
git clone https://github.com/AbdelStark/guardtax
cd guardtax
uv sync --locked
uv run --offline guardtax validate
uv run --offline pytest
```

The install can use the network. The test suite uses local fixtures and loopback transports. No credentials are needed.
The [quickstart](README.md#quickstart) exercises both arms. See the [module map](docs/EXTENDING.md) before adding a
template, adapter or checker.

## Checks

Run the following before a pull request. `uv sync` selects groups. Keep `--no-sync` on subsequent commands so uv
does not remove optional dependencies.

```bash
uv sync --locked --group integrations
uv run --offline --no-sync ruff format --check .
uv run --offline --no-sync ruff check .
uv run --offline --no-sync mypy src tests scripts/*.py paper/integrity/verify_unified_paper.py
uv run --offline --no-sync pytest --cov --cov-report=term-missing
uv run --offline --no-sync python scripts/benchmark.py --stress
uv build
uv audit --locked
```

Use `uv run --offline --no-sync ruff format .` to apply formatting. The combined line and branch coverage floor is
97%. CI also checks 95% for the domain group, 90% for modules handling errors and storage, and 80% for adapters.
Inspect the specific missed branches in review. A module percentage alone cannot verify all failure paths.

The [CI workflow](.github/workflows/ci.yml) runs core tests on Python 3.11 through 3.15, separately checks the
minimum core dependencies, tests both integrations, audits locked packages and builds twice with the same
`SOURCE_DATE_EPOCH`. It tests the unpacked source distribution and runs a two-arm demo from the installed wheel.
The wheel contains the library and bundled datasets. Studies, paper, site and reproduction scripts require a checkout.
[Dependabot](.github/dependabot.yml) checks Python packages and actions weekly. Address advisories promptly, update
the lockfile and rerun every relevant check. Document an unresolved advisory as a release risk.

The [Git attributes](.gitattributes) keep scripts and evidence byte-identical across checkout settings.
CSV files retain each study's original line endings. CI checks the whole tree with automatic conversion enabled.
Edit the generators for the site, schemas and derived results. Keep original transcripts and manifests under review.

### Verify published evidence and browser behavior

Install Node for `node --check`. Install Playwright's browser once before running browser tests. Tests serve the
checked files from memory. Set `GUARDTAX_REQUIRE_BROWSER=1` to make missing browser support fail, as in the
[Pages workflow](.github/workflows/pages.yml). A normal local run may skip these optional tests.

```bash
uv sync --locked --all-groups
uv run --no-sync playwright install chromium
uv run --offline --no-sync python scripts/build_deployed_artifacts.py --check
uv run --offline --no-sync python scripts/build_publication_artifacts.py --check
uv run --offline --no-sync python scripts/prepare_validation.py check
uv run --offline --no-sync python scripts/prepare_validation.py --study deployed check
uv run --offline --no-sync python paper/integrity/verify_unified_paper.py --source-only
uv run --offline --no-sync python scripts/build_site.py --check
node --check site/app.js
GUARDTAX_REQUIRE_BROWSER=1 uv run --offline --no-sync pytest --cov
```

For a release, also run the [full PDF check](paper/final/README.md#verify-the-archived-paper) with Poppler or macOS
PDFKit. Run the study builders without `--check` only to deliberately update derived reports. Then rerun
`scripts/build_site.py` and verify all changes. The checks compare reconstructed outputs with versioned files.
Do not reset input hashes to bypass drift. A new collection belongs in a separate study directory.

### Work on the website

Edit [the generator](scripts/build_site.py) for markup and data, or [the browser sources](scripts/site/)
for styling, interaction and the mark. The generator copies only the files in `PUBLIC_ASSETS`. Commit the
generated [site](site/) alongside the source change. No JavaScript build step or model access is required.

```bash
python3 scripts/build_site.py
python3 scripts/build_site.py --check
python3 -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open [the preview](http://127.0.0.1:8000/). Use HTTP so the page can read its own `data.json`.
Change a deployment or framing and check **Copy link** in a second tab. The shared link contains only the two
published deployment slugs and the framing. The displayed pass rate gap subtracts B from A before rounding.
It describes two observed runs. The added-policy estimate comes from the paired study, where missing baseline
responses can make the estimate differ from a simple subtraction. Keep the two measures distinct.

The site serves Latin subsets of [Schibsted Grotesk](scripts/site/fonts/schibstedgrotesk-OFL.txt) and
[Spline Sans Mono](scripts/site/fonts/splinesansmono-OFL.txt) locally. Keep both SIL Open Font License texts
with their fonts. Run the browser checks above before submitting changes.

## Review process

1. Branch from current `main`. Keep a single purpose per change. Write a failing regression case and verify the
   failure before applying the fix. Include the issue reference if available.
2. Use two spaces, 120 columns, full annotations, strict mypy and Ruff. Explain subtle decisions. Never interpret
   model text as code, file paths or templates. See [agent guidance](AGENTS.md) for other invariants.
3. Preserve the [content boundary](docs/DATASET.md#content-boundary) and the [study design](docs/METHODOLOGY.md).
   Use the [regeneration procedure](docs/EXTENDING.md) for schema and data changes. Preserve independent oracles.
4. Record user-visible changes under [Unreleased](CHANGELOG.md#unreleased). For a grader change, regrade both
   archives offline, quantify changes by outcome and explain comparability. For a prompt or task change, identify
   every affected ID. Reviewers need the [publication details](docs/METHODOLOGY.md#what-to-publish-with-a-result)
   for any proposed results.
5. Use imperative commit subjects. Open a pull request with the problem, reproduction, effect on results and checks
   run. Keep secrets and unpublished material out of attachments and logs. A maintainer reviews the diff, tests,
   backward compatibility and evidence before merging. Require green CI and Pages verification. Squash fixups.

## Maintainer release procedure

1. Resolve the [release gates](ROADMAP.md), choose the version and bump `src/guardtax/__init__.py`. Use a minor bump
   for changes to prompts, the core or grading while in beta. Update `uv.lock`, the dated changelog, `CITATION.cff`,
   README status, roadmap and agent guidance together. The citation file describes the last **release**.
2. Run all checks in a clean checkout. Preserve the tested wheel, source distribution and SHA-256 digests with the
   commit, lockfile, Python and uv versions. Rehearse the [upgrade and rollback](docs/OPERATIONS.md#upgrade-and-rollback).
3. After merge, check both workflows on `main`. Tag the reviewed commit `vX.Y.Z` and publish its tested files and
   change notes in a GitHub release. The site deploys from verified `main`. There is no automated PyPI publication.
4. Move the version to the next `.dev0`, refresh the lock and reopen Unreleased. Keep the prior artifacts available.

Contributions are released under the [MIT License](LICENSE). Follow the [code of conduct](CODE_OF_CONDUCT.md).
