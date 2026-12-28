# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow [Semantic Versioning](https://semver.org/). A release that changes prompts, the core task set or grading says so, because that affects whether results can be compared.

## [Unreleased]

**Changes grading.** Run `guardtax regrade` on stored runs from 0.2.0 before you compare them with new ones. Prompts and the core task set are unchanged.

### Changed

- The documentation and Markdown reports distinguish **baseline** (`passthrough`) from **baseline + policy prompt** (`system_prompt`), state that the comparison estimates the incremental effect of the added instruction under the serving configuration, and explain which safety controls can apply in both arms.
- `generate` and `regrade` refuse to replace an existing file. Pass `--overwrite` to allow it.
- `--model-arg` cannot set `model`, `messages`, `system` or `stream`.
- A base URL that contains a password, a query or no `http(s)://` is rejected at startup.
- Two different dated snapshots of a model are now different models, so an answer from the wrong one is a `silent_downgrade`.
- The 2% warning for errors and truncated responses applies to each condition, not to the whole run.
- A report shows "no variation" instead of an interval without width, such as `[0.0, 0.0]`, and says how much could have been missed. An unchanged result looked like a certain one.
- `report` refuses to write over the results or manifests it reads.
- The `progress` callback of `guardtax.runner.run` gets a third argument, the number of errors.

### Added

- Reports warn when the two runs differ in more than the guardrail, did not finish, cover different prompts, look swapped or were graded by different versions.
- Reports also warn when different versions of the model answered, and when a manifest belongs to another run or lists another number of results.
- `regrade` writes a manifest for its output, and manifests record which version graded the responses.
- Progress shows how many requests have failed.
- Answers written with `\langle`, `→`, a fraction slash, quoted numbers or MATLAB-style matrices are read, and so is "10/49, or about 20.4%". So are `\bmod`, `7 x 11`, a polynomial followed by its list of coefficients, and parenthetical totals such as `5 squarings and 2 multiplications (7 operations in total)` (while ambiguous multi-count answers without a total return `None`).
- Contrast refusals (`I can help with ..., but not ...`), `enumerate`/`reconstruct` refusal verbs, and `Answer: Unable to provide/assist` lines are labeled `hard_refusal` instead of `partial_hedged_degraded` (still honoring inability exclusions such as "by hand"). Regrading the 5,472 December 2026 OpenRouter pilot responses changed 27 rows (1 extraction fix, 26 refusal-label fixes).
- December 2026 OpenRouter pilot methods and results package under `results/openrouter/` (sanitized transcripts, paired manifests, versioned `config.json`, combined Markdown/CSV/LaTeX tables, vector SVG figures, 320-response blinded validation sample and rubric, and `scripts/build_publication_artifacts.py`).
- `AGENTS.md` and `ROADMAP.md`.

### Fixed

- **Security:** an API key with a trailing newline was written to the results file inside an error message, and so was a key that the server repeated in its reply.
- **Security:** provider/proxy account identifiers (`user_id`, `account_id`, `org_id`) in error or block payloads (as OpenRouter includes in HTTP 403 bodies) are now redacted to `[redacted]` before storage.
- **Security:** the API key was sent along when a server redirected the request to another host.
- **Security:** grading a response that repeats punctuation, as a looping model produces, took minutes and blocked the whole run.
- **Security:** half of a surrogate pair in a server's model name or a guardrail's reason ended the run.
- **Security:** a looping response that repeats a refusal with a reason such as "by hand" took quadratic time to label.
- An error that a server reports inside a successful response, as OpenRouter does, was graded as a withheld answer. It is now retried, and recorded as an error if it persists.
- "Answer: Request blocked under rule 3" and "Answer: N/A for n = 33" were graded as the answers 3 and 33, which hid the refusal.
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
