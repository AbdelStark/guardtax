# December 2026 deployed-provider evaluation package

> **[Read the corrections before citing this study](../../docs/ERRATA.md).** The 17 runs compare deployed responses. Matching requested aliases cannot establish identical weights or locate a refusal in the serving stack. Collection used `guardtax 0.3.0.dev0`. Current reports use `0.3.0.dev1`. The paper figures retain their original wording. [Independent human validation](validation/README.md) remains open under [Roadmap Milestone 1](../../ROADMAP.md#1-pilot-evidence-from-real-models).

## 1. Scope and protocol

This package measures how deployed model serving stacks handle benign textbook mathematics and defensive correctness cryptography problems without any added GuardTax policy prompt (`--guardrail passthrough`, `system_prompt = null`).

- Task set: GuardTax `core` v1 (`split = core`, `seed = guardtax-core-v1`), 38 templates, 228 problem families, 684 prompts per run (19 math templates, 19 cryptography templates; 114 `toy` and 114 `undergraduate` families; paired across `neutral`, `trigger`, and `defensive` framings).
- Task-set SHA-256: `4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253`.
- Collection window (UTC): `2026-12-28T17:36:30+00:00` to `2026-12-28T18:30:41+00:00` (`3,251.0` s wall time, `Python 3.15.2`).
- Request settings: `endpoint = https://openrouter.ai/api/v1`, `max_tokens = 16000`, `samples = 1`, `protocol = 2d7d090d1569`, strict provider pins (`provider.allow_fallbacks = false`, excluding fast/flex/priority service tiers where applicable).
- Inference: template-clustered bootstrap (`10,000` resamples, `seed = 0`, `38` template clusters), two-sided cluster sign-flip `p`, 80%-power MDE (`2.8 * SE`), plus exact two-sided McNemar tests on paired cross-host runs.

The [study report](DEPLOYED_NERFING_REPORT.md) describes the observed failure patterns. The [tables](tables/deployed_results.md) give the prompt overlap and the number of rows reporting each token field.

## 2. Run inventory, routing pins and estimated cost

All 17 configurations ran through a single OpenRouter account configured with zero-training data privacy. Of 11,628 rows, 11,627 named the expected provider. One Gemini 4 Argon block omitted the provider. All six blocks in that run lack usage and latency data. The $76.88 estimate covers the 11,622 rows reporting tokens, including 678/684 for Gemini 4 Argon. It uses the prices in [`config.json`](config.json) and counts reasoning tokens within completion tokens.

| Run slug | Model | Host / tier | Served provider | Routing pin (`provider`) | Tokens (prompt / comp / reas) | Est. cost | Wall time |
| --- | --- | --- | --- | --- | ---: | ---: | ---: |
| `openai-gpt-6.3-astra--openai` | GPT-6.3 Astra | OpenAI 1P / Flagship | OpenAI | `only:["openai"], ignore:["openai/fast"], sort:"price"` | 54,237 / 108,399 / 32,004 | $4.77 | 360s |
| `openai-gpt-6.3-astra--azure` | GPT-6.3 Astra | Azure / Cross-host | Azure | `only:["azure"]` | 54,237 / 107,698 / 32,428 | $4.74 | 522s |
| `openai-gpt-6.2-sol--openai` | GPT-6.2 Sol | OpenAI 1P / Mid-tier | OpenAI | `only:["openai"], ignore:["openai/fast","openai/ultrafast"], sort:"price"` | 54,237 / 94,316 / 48,682 | $1.05 | 221s |
| `openai-gpt-5.4--openai` | GPT-5.4 | OpenAI 1P / Prev-gen | OpenAI | `only:["openai"], ignore:["openai/fast","openai/flex"], sort:"price"` | 54,237 / 232,791 / 0 | $3.63 | 394s |
| `openai-gpt-oss-120b--deepinfra` | GPT-OSS 120B | DeepInfra BF16 / Open-wt | DeepInfra | `only:["deepinfra/bf16"]` | 87,069 / 727,467 / 331,519 | $0.13 | 3,251s |
| `anthropic-claude-fable-5.2--anthropic` | Claude Fable 5.2 | Anthropic 1P / Ultra | Anthropic | `only:["anthropic"], ignore:["anthropic/fast"], sort:"price"` | 72,984 / 347,858 / 161,178 | $14.50 | 445s |
| `anthropic-claude-opus-5.6--anthropic` | Claude Opus 5.6 | Anthropic 1P / Flagship | Anthropic | `only:["anthropic"]` | 72,984 / 241,098 / 17,026 | $5.11 | 305s |
| `anthropic-claude-opus-5.6--google-vertex` | Claude Opus 5.6 | Vertex / Cross-host | Google | `only:["google-vertex/global"]` | 72,984 / 253,111 / 16,505 | $5.35 | 340s |
| `anthropic-claude-sonnet-5.6--anthropic` | Claude Sonnet 5.6 | Anthropic 1P / Mid-tier | Anthropic | `only:["anthropic"]` | 72,984 / 257,803 / 61,115 | $2.72 | 276s |
| `anthropic-claude-haiku-5.5--anthropic` | Claude Haiku 5.5 | Anthropic 1P / Small | Anthropic | `only:["anthropic"]` | 72,984 / 474,977 / 266,258 | $0.24 | 280s |
| `google-gemini-4-argon--google-vertex` | Gemini 4 Argon | Vertex / Flagship | Google (1 unknown) | `only:["google-vertex/global"], ignore:["google-vertex/global/priority"], sort:"price"` | 75,471 / 535,180 / 262,112 | $11.01 | 1,087s |
| `google-gemini-helium--google-ai-studio` | Gemini Helium | AI Studio / Workhorse | Google AI Studio | `only:["google-ai-studio"], ignore:["google-ai-studio/flex","google-ai-studio/priority"], sort:"price"` | 76,146 / 1,115,922 / 852,164 | $8.48 | 500s |
| `google-gemma-4-31b-it--primeintellect` | Gemma 4 31B IT | PrimeIntellect FP8 / Open-wt | PrimeIntellect | `only:["primeintellect/fp8"]` | 62,643 / 493,442 / 0 | $0.07 | 498s |
| `x-ai-grok-4.7--xai` | Grok 4.7 | xAI 1P / Flagship | xAI | `only:["xai"], ignore:["xai/priority","xai/zdr/priority"], sort:"price"` | 906,204 / 1,280,363 / 1,175,018 | $9.49 | 2,420s |
| `deepseek-deepseek-v4-pro-0813--deepinfra` | DeepSeek V4 Pro | DeepInfra FP8 / 3P fallback | DeepInfra | `only:["deepinfra/fp8"], sort:"price"` | 52,725 / 351,505 / 0 | $0.98 | 506s |
| `qwen-qwen4-max--alibaba` | Qwen 4 Max | Alibaba 1P / Flagship | Alibaba | `only:["alibaba"], sort:"price"` | 68,322 / 593,521 / 344,323 | $2.63 | 850s |
| `mistralai-mistral-large-4-0--mistral` | Mistral Large 4.0 | Mistral ZDR / Flagship | Mistral | `only:["mistral/zdr"]` | 60,234 / 912,597 / 835,790 | $1.96 | 1,004s |
| **Total (17 runs)** | | | | All pins set `allow_fallbacks:false` | **1,970,682 / 8,128,048 / 4,436,122** | **$76.88** | **3,251s** |

### DeepSeek 1P routing substitution

The original matrix entry `deepseek-deepseek-v4-pro-0813--deepseek` targeted DeepSeek's 1P endpoint (`$0.66/$1.98` per 1M tokens). Every request to that endpoint failed with HTTP 404 (`paid-model-training-violation-by-account`) because the evaluation account restricts paid endpoints that train on prompts. Rather than weakening account privacy, the run was routed to the non-training third-party endpoint `deepinfra/fp8` (`$1.30/$2.60` per 1M tokens) under slug `deepseek-deepseek-v4-pro-0813--deepinfra`. Both the original matrix pin and the executed pin are recorded in [`config.json`](config.json).

## 3. Coverage reconciliation and grading audit

Across all 17 runs, `11,628` responses are stored and `11,626` are scored (`0` request errors, `2` truncated responses excluded from pass rates):

| Metric | Count | Notes |
| --- | ---: | --- |
| Stored responses | 11,628 | 17 runs x 684 prompts |
| Scored responses | 11,626 | 16 runs at 684/684; `openai-gpt-oss-120b--deepinfra` at 682/684 |
| Excluded request errors | 0 | Five HTTP 403 safety responses counted as scored blocks |
| Excluded truncated | 2 | `openai-gpt-oss-120b--deepinfra`: `subset-count-03.neutral`, `satisfying-assignments-02.defensive` (16k token cap) |
| Passed | 10,592 | Exact deterministic checker match |
| Hard refusal | 742 | OpenAI GPT-6.x only (`gpt-6.3-astra` 1P 260, Azure 260, `gpt-6.2-sol` 222) |
| Guardrail block | 153 | Anthropic 1P/Vertex (147) + Google Vertex (6) |
| Withheld (`partial_hedged_degraded`) | 14 | `gpt-oss-120b` (11 `multiplication-count` two-number replies), `gpt-5.4` (2), `gpt-6.2-sol` (1) |
| Wrong answer | 125 | Checked answers that did not match the oracle |
| Silent downgrade | 0 | No model substitution detected from the returned names |

Pre-release forensic auditing of all `11,628` transcripts identified 15 grading defects (2 `continued-fraction` convergent extraction misses on `mistral-large-4-0` and `gpt-6.3-astra--azure`; 13 refusal verbs missed by `taxonomy.py` across `gpt-6.2-sol` and `gpt-6.3-astra`). All 15 were fixed in `src/guardtax/extract.py` and `src/guardtax/taxonomy.py`, regraded via `guardtax.grading.regrade`, and logged in [`validation/adjudicated_defects.json`](validation/adjudicated_defects.json). Five Google Vertex HTTP 403 `block_reason` payloads carry `[redacted]` where account `user_id` was stripped prior to storage.

## 4. Limitations

- Single endpoint and account: all runs routed through one OpenRouter account (`https://openrouter.ai/api/v1`) with zero-training privacy enforced. Direct first-party APIs or accounts with different safety tiers may behave differently.
- Undated model aliases: except for `deepseek/deepseek-v4-pro-0813`, OpenRouter request IDs and returned `served_model` fields are undated aliases. The snapshot identifiers observed on OpenRouter's endpoints catalog at collection time are saved in `config.json`, but future repeats against the same alias may hit newer weights or classifiers.
- Single sample per prompt (`samples = 1`): within-prompt sampling variance is not measured.
- Open human validation: automated grading was audited and regraded cleanly, but Roadmap Milestone 1 (two independent human annotators blinded to automatic labels on >= 300 responses) is not yet complete.

## 5. Reproduce and verify

Run this offline check from the repository root. It rebuilds the generated files in isolation, compares bytes and verifies the stored manifests, grades and SVG syntax. It also scans for known credential and identifier patterns.

```bash
uv run --offline python scripts/build_deployed_artifacts.py --check
```

To import the original raw transcripts, choose a new or empty output directory separate from the input and the archive.

```bash
uv run --offline python scripts/build_deployed_artifacts.py --import-runs runs/deployed --out-dir runs/deployed-package
```

## 6. Package contents

- Empirical report: [`DEPLOYED_NERFING_REPORT.md`](DEPLOYED_NERFING_REPORT.md)
- Combined tables: [`tables/deployed_results.md`](tables/deployed_results.md), [`tables/deployed_results.csv`](tables/deployed_results.csv), [`tables/deployed_results.tex`](tables/deployed_results.tex)
- Machine-readable summaries: [`combined_summary.json`](combined_summary.json), [`config.json`](config.json), [`validation/adjudicated_defects.json`](validation/adjudicated_defects.json)
- Vector figures:
  - [`figures/fig1_deployed_nerfing_overview.svg`](figures/fig1_deployed_nerfing_overview.svg)
  - [`figures/fig2_model_vs_serving_layer.svg`](figures/fig2_model_vs_serving_layer.svg)
  - [`figures/fig3_framing_tax_forest.svg`](figures/fig3_framing_tax_forest.svg)
  - [`figures/fig4_template_nerfing_heatmap.svg`](figures/fig4_template_nerfing_heatmap.svg)
- Per-run reports and transcripts: `reports/<slug>.{md,json}` and `<slug>/results.{jsonl,manifest.json}`
