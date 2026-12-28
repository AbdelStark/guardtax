# Changelog

Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow [Semantic Versioning](https://semver.org/). A release that changes prompts, the core task set or grading says so, because that affects whether results can be compared.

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
- `results/`, with a first pilot run on a real model. The tests regrade it.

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
