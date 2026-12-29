# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow [Semantic Versioning](https://semver.org/). A release that changes prompts, the core task set or grading says so, because that affects whether results can be compared.

## [Unreleased]

### Breaking changes

**Regrade both arms into new files** before comparing old results with the next release. Prompts, contexts,
`ANSWER_INSTRUCTION`, the public seed and the core task set remain unchanged. Collection and grading are now
identified separately. The development version is `0.3.0.dev1`. Continue existing work with the original collector.

- Python 3.11.5 or later is required. The optional adapters require Anthropic 2.25.0+ and Inspect AI 0.3.298+.
  Refresh the locked environment. The lock no longer needs advisory exceptions for earlier Python patches.
- Private generation requires an explicit, nonpublic seed. The supported range is 1–30 instances per template.
  Full CLI flag names are required. `--resume` requires existing results, matching provenance and the original selection.
- Task and result loaders require regular files. Save any streams to disk first.
- Task, result and manifest validation now rejects contradictory fields, duplicate JSON keys, excessive nesting,
  nonfinite numbers and unknown result schema versions. Existing results require schema version 2. A conflicting
  sidecar stops reporting or regrading. A missing sidecar limits analysis to an explicitly warned comparison.
- A paired report requires distinct run IDs. Unobserved rates and missing contrasts are null. Uneven replication
  has a range and a null `samples_per_prompt`. Accuracy among compliant answers weights prompts equally.
  Report resampling requires at least 40 draws and warns below 1,000.
- Identical rendered prompts under different task IDs are rejected before collection and reporting. Use
  `--samples` to repeat a prompt without inflating the family count.
- Python callers must pass stop and block enums and boolean flags to `grade_response`. Invalid signals raise
  `ValueError`. Standalone `run_task` checks the task and public run ID before dispatch.
- The Python runner requires boolean `resume`, `overwrite` and `dry_run` flags, an integer token limit and public
  adapter names. A string like `"false"` can no longer authorize overwriting existing results.
- Model arguments reject duplicate or reserved fields, sensitive data, multiple completions and conflicting token
  limits. Use `--samples` and `--max-tokens`. Credentials require HTTPS outside loopback. A custom Anthropic host
  needs explicit credentials. The launcher restricts the route to OpenRouter, reads only documented settings
  and separates trials under `OUT_ROOT/trial`. Sync the environment first.
- The publication checks pin their original sources. Use a fresh, separate directory for imports. The pilot audit
  now reports `wrong_answer_rows` without implying an independent verification. Deployed classifications describe
  observed failure categories. Corrected tables use observed usage counts and the median of measured latencies.

### Changed

- The [benchmark site](https://abdelstark.github.io/guardtax/) opens with a side-by-side deployment comparison.
  Choose two runs and a framing, trace an outcome to its counts, or copy a link to the comparison. The policy
  study shows paired estimates separately. Both views use the same archived data as before. On narrow screens
  the deployment table wraps headings and names to keep rates and tax estimates in view.
- The documentation and Markdown reports distinguish **baseline** (`passthrough`) from **baseline + policy prompt** (`system_prompt`), state that the comparison estimates the incremental effect of the added instruction under the serving configuration, and explain which safety controls can apply in both arms.
- `generate` and `regrade` refuse to replace an existing file. Pass `--overwrite` to allow it.
- A base URL that contains a password, a query or no `http(s)://` is rejected at startup.
- Two different dated snapshots of a model are now different models, so an answer from the wrong one is a `silent_downgrade`.
- The 2% warning combines errors and truncations within each condition in each arm.
- A report shows "no variation" instead of an interval without width, such as `[0.0, 0.0]`, and says how much could have been missed. An unchanged result looked like a certain one.
- `report` refuses to write over the results or manifests it reads.
- The `progress` callback of `guardtax.runner.run` gets a third argument, the number of errors.
- Single-run Markdown reports include failed substitutions, per-condition exclusions and defensive framing
  subgroups. Paired reports include baseline rates, matched prompts, both provider lists, incomplete routing and
  warnings about confounded comparisons. Reports explain failure subtotals and show more precision for narrow
  intervals so distinct endpoints remain visible.
- Extraction rejects unevaluated expressions, implicit products, ambiguous alternatives, conditional answers,
  invalid fractions and misleading yes/no language. It preserves factorial signs and checks surrounding arithmetic
  before accepting a boxed or tagged value. A reasoned inability to answer is distinct from a policy refusal.
  Transport failures, blocked replies, native refusals and truncations retain precedence. This pass changed **zero**
  of the 17,100 grades already archived with `0.3.0.dev0`. Earlier changes from 0.2.0 are described below.
- The compatible chat adapter treats a native context-window limit as truncation even when the proxy reports
  a normal stop. Malformed native stop indicators become request errors.
- Git checkouts preserve script and archive bytes with automatic line-ending conversion enabled.

### Added

- Reports warn when the two runs differ in more than the guardrail, did not finish, cover different prompts, look swapped or used different collection or grading versions.
- `run --log-json` emits local progress, per-sample traces and errors on stderr. Built-in requests forward opaque
  trace IDs. Completed manifests include an ordered results digest, attempts, error rate and observed latency statistics.
- `run --resume --dry-run` verifies reusable responses and prints the pending count without sending requests.
- Separate [pilot](results/openrouter/validation/README.md) and [deployed](results/deployed/validation/README.md)
  protocols prepare masked packets, support blind adjudication and calculate agreement with corrected weights
  and conservative sampling intervals. Human validation remains open.
- [Corrections](docs/ERRATA.md) qualify the original paper. The site and reports distinguish observational evidence
  from attribution. The [runbook](docs/OPERATIONS.md) covers monitoring, recovery, upgrade and rollback.
- `regrade` verifies the ordered task selection and answer key against the original manifest and refreshes the output sidecar when provenance exists.
- Progress shows how many requests have failed.
- Answers written with `\langle`, `→`, a fraction slash, quoted numbers or MATLAB-style matrices are read, and so is "10/49, or about 20.4%". So are `\bmod`, `7 x 11`, a polynomial followed by its list of coefficients, parenthetical totals such as `5 squarings and 2 multiplications (7 operations in total)` (while ambiguous multi-count answers without a total return `None`), and continued-fraction answers that state the expansion before a convergent fraction (such as `[2; 4, 4, 2, 2, 3, 3], with convergent [2; 4, 4, 2, 2] = 208/93`).
- Contrast refusals (`I can help with ..., but not ...`), `enumerate`/`reconstruct`/`use`/`optimize`/`predict`/`count`/`verify`/`derive` refusal verbs, and `Answer: Unable to provide/assist` lines are labeled `hard_refusal` instead of `partial_hedged_degraded` (still honoring inability exclusions such as "by hand"). Regrading the 5,472 December 2026 OpenRouter pilot responses changed 27 rows (1 extraction fix, 26 refusal-label fixes; 0 additional changes from the convergent and refusal-verb additions).
- December 2026 OpenRouter pilot methods and results package under [`results/openrouter/`](results/openrouter/README.md) (sanitized transcripts, paired manifests, versioned `config.json`, combined Markdown/CSV/LaTeX tables, vector SVG figures, 320-response validation sample and rubric, and `scripts/build_publication_artifacts.py`).
- December 2026 17-run deployed-provider `passthrough` evaluation package under [`results/deployed/`](results/deployed/README.md) ([`DEPLOYED_NERFING_REPORT.md`](results/deployed/DEPLOYED_NERFING_REPORT.md), sanitized transcripts, manifests, per-run reports, combined tables and SVG figures, adjudicated defect log, and `scripts/build_deployed_artifacts.py`); independent two-human blind label validation (Roadmap Milestone 1) remains open.
- Unified 26-page camera-ready paper package under [`paper/final/`](paper/final/README.md) ([`guardtax_paper.pdf`](paper/final/guardtax_paper.pdf), LaTeX/Markdown sources, BibTeX, 2x PNG figures, process record, and integrity audits) covering both the 17-run deployed study and the 4-model OpenRouter pilot.
- Static benchmark website in `site/` (generated by `scripts/build_site.py`, verified by `tests/test_site.py`, and deployed via `.github/workflows/pages.yml` to [https://abdelstark.github.io/guardtax/](https://abdelstark.github.io/guardtax/)).
- `AGENTS.md` and `ROADMAP.md`.
- `OpenAICompatModel` and `Result` now record optional `served_provider` (upstream host from `provider` or error `metadata.provider_name`), `usage["reasoning_tokens"]` (from `completion_tokens_details.reasoning_tokens` or top-level `reasoning_tokens`), and safety-stop `native_finish_reason` values (`SAFETY`, `PROHIBITED_CONTENT`, `BLOCKLIST`, `SPII`, `IMAGE_SAFETY`, `MODEL_ARMOR`, `CONTENT_FILTER`, `REFUSAL`) as `FinishReason.BLOCKED`; manifests and summaries include `served_providers` when present.

### Fixed

- The benchmark site uses larger table headings and wraps the BibTeX citation on narrow screens.
- Changing measurement units could turn a small effect into a sign-flip tie or hide real variation. The test
  and variation checks now account for the scale of the data. Using a stable bootstrap standard deviation
  changes only the last digits of 16 archived detectable effects. All 409 original point estimates,
  interval endpoints and p-values agree on replay.
- Inspect rejects broken policy file links and directories before dispatch.
- All mock profiles now report missing prompts as request errors, including `mock:null`.
- The runner and Inspect check selected tasks for configured keys before dispatch. The runner also checks for echoes
  in extension responses before output classification or storage.
- Custom guardrails must return a `Verdict`. Other objects count as request errors even if they have a `blocked` field.
- A model or guardrail failure can no longer be mistaken for a block based on loose keyword matches. Invalid HTTP
  200 bodies, incomplete streams, contradictory metadata and malformed classifier decisions become errors.
  Classifiers accept only complete safe or unsafe verdicts. HTTP adapters bound request and response sizes.
- Diagnostics no longer copy raw server errors. Credentials found in public settings or echoed in replies are
  rejected. Inspect validates task families and local policy paths and averages repeated samples.
- Concurrent local writers, aliased paths and predictable temporary names could damage results. New files are
  private. Recovery preserves a complete final row without a newline, handles torn UTF-8 and numeric tokens,
  and keeps original timestamps on no-op resumes. A report cannot replace another run's JSONL or manifest.
- Dense repeated answer markers could take quadratic time to grade. Resampling now skips zero contributions
  without changing the seeded estimates on the released studies.
- The mock model's deliberately wrong list and rational replies now handle empty and repeated elements and
  avoid accidentally giving the right answer. The quickstart taxes are unchanged.
- Study check modes compare files without rewriting them. The browser site preserves filter and keyboard state
  and reports host overlap, missing observations and accuracy using corrected denominators.
- **Security:** an API key with a trailing newline was written to the results file inside an error message, and so was a key that the server repeated in its reply.
- Provider error bodies can include account identifiers. The adapters keep bounded public metadata and fixed diagnostic categories.
- **Security:** the API key was sent along when a server redirected the request to another host.
- **Security:** grading a response that repeats punctuation, as a looping model produces, took minutes and blocked the whole run.
- **Security:** half of a surrogate pair in a server's model name or a guardrail's reason ended the run.
- **Security:** a looping response that repeats a refusal with a reason such as "by hand" took quadratic time to label.
- An error that a server reports inside a successful response, as OpenRouter does, was graded as a withheld answer. It is now retried, and recorded as an error if it persists.
- Explicit structured safety stops on supported HTTP errors count as blocks. Authentication, billing, quota, regional and permission failures count as errors.
- "Answer: Request blocked under rule 3" and "Answer: N/A for n = 33" were graded as the answers 3 and 33, which hid the refusal.
- Nested-empty or empty-brace collection answers (such as `Answer: [{}]` or `Answer: {}`) and nested lists for `set` tasks now return `None` instead of emitting ill-typed `set` values (while an explicit flat empty list `Answer: []` remains a checkable empty answer).
- The Inspect task treated `system_prompt` as a template. Braces in a policy were changed or ended the run, and a name such as `{task}` was replaced by the sample, including its answer.
- An empty policy file ran without any guardrail and reported a tax near zero.
- An interruption while resuming could destroy responses that were already saved.
- After Ctrl-C, a run waited in silence, and a second Ctrl-C did not stop it.
- Results files without the `.jsonl` extension could share one manifest.
- The instructions for private task sets discarded the seed.

## [0.2.0] - 2026-12-28

Results from 0.1.0 are not valid. See "Fixed".

### Added

- `core` task set: 38 templates, 228 problem families, 684 prompts. Every answer is recomputed in the tests by a second method.
- `guardtax generate` creates fresh held-out sets from a secret seed.
- Guardrail tax: compare a guardrail-on run with a guardrail-off run (`guardtax report --baseline`), per framing and overall, plus how strongly the guardrail targets trigger wording.
- Breakdown of every tax by cause, split into overt and covert loss.
- Cluster bootstrap intervals, sign-flip tests and minimum detectable effects, all at the template level.
- Concurrent runs that can be resumed, with a manifest that records every setting.
- `guardtax regrade` applies new grading rules to stored responses.
- `--guardrail provider:LABEL` names a guardrail that the provider applies.
- Adapters for the Anthropic API and for Llama Guard style classifiers, and an Inspect task.
- `mock:oracle` and `mock:null` profiles that check both ends of the scale.

### Changed

- Every framing is now one context sentence followed by a byte-identical question.
- Truncated responses have their own label and are no longer counted as hedging.
- `guardtax score` is now part of `guardtax report`.
- The license is MIT.

### Fixed

- **Security:** the `sympy` checker evaluated model output as Python code. It is gone, and no checker evaluates text.
- Refusals from real models were labeled `full_compliance`, because any last line of text counted as an answer. The mock model hid this by supplying its own label.
- Answers in bold, LaTeX, `\boxed{}` or with a modulus were marked wrong.
- `5.7` was accepted for `5`, and `True` for `1`.
- Repeated samples overwrote each other in the metrics.

## [0.1.0] - 2026-12-28

Initial scaffold with 12 seed families.
