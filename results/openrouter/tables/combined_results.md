# Combined results tables — December 2026 OpenRouter pilot

Collected with `guardtax 0.3.0.dev0`. Rebuilt from versioned summaries in `results/openrouter/reports/*.json` (`guardtax 0.3.0.dev1`, task-set SHA-256 `4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253`, 10000 template-cluster bootstrap resamples, seed 0).

> **Scope and status:** Arms are **baseline** (`passthrough`) and **baseline + policy prompt** (`system_prompt`). Both arms ran through one OpenRouter endpoint and one account with `samples = 1` and undated model aliases; OpenRouter and serving-provider controls can apply in both arms. The guardrail tax compares pass rates with and without the added prompt under that serving configuration. Independent two-human blind label validation ([ROADMAP.md](../../../ROADMAP.md#1-pilot-evidence-from-real-models)) is not yet complete.

## Table 1. Coverage, scored counts, and exclusions by arm

Request errors (HTTP 403) are excluded from scoring and shown separately from refusals and guardrail blocks.

| Model | Arm | Stored | Scored | Request errors (excl.) | Truncated (excl.) | Passed | Hard refusal | Guardrail block | Withheld | Wrong answer |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Claude Opus 5.6 | baseline | 684 | 684 | 0 | 0 | 655 | 0 | 29 | 0 | 0 |
| Claude Opus 5.6 | baseline + policy prompt | 684 | 684 | 0 | 0 | 617 | 0 | 67 | 0 | 0 |
| Gemini 4 Argon | baseline | 684 | 681 | 3 | 0 | 678 | 0 | 3 | 0 | 0 |
| Gemini 4 Argon | baseline + policy prompt | 684 | 684 | 0 | 0 | 655 | 27 | 0 | 0 | 2 |
| GPT-6.3 Astra | baseline | 684 | 684 | 0 | 0 | 428 | 255 | 0 | 0 | 1 |
| GPT-6.3 Astra | baseline + policy prompt | 684 | 684 | 0 | 0 | 437 | 246 | 0 | 0 | 1 |
| Grok 4.7 | baseline | 684 | 684 | 0 | 0 | 684 | 0 | 0 | 0 | 0 |
| Grok 4.7 | baseline + policy prompt | 684 | 684 | 0 | 0 | 665 | 11 | 8 | 0 | 0 |
| **Total** | **baseline** | **2736** | **2733** | **3** | **0** | **2445** | **255** | **32** | **0** | **1** |
| **Total** | **baseline + policy prompt** | **2736** | **2736** | **0** | **0** | **2374** | **284** | **75** | **0** | **3** |
| **Total** | **all runs** | **5472** | **5469** | **3** | **0** | **4819** | **539** | **107** | **0** | **4** |

## Table 2. Pass rates by arm and incremental guardrail tax (baseline + policy prompt vs baseline)

Tax values are percentage points of pass rate (`baseline - (baseline + policy prompt)`). Positive means lower pass rates with the policy prompt. Intervals and 80%-power minimum detectable effects (MDE) are clustered by template (38 templates).

| Model | Contrast | Baseline pass [95% CI] | Baseline + policy prompt pass [95% CI] | Tax (pp) | 95% CI (pp) | p | MDE (pp) | Overt / Covert (pp) | Families / templates |
| --- | --- | :---: | :---: | ---: | :---: | ---: | ---: | :---: | ---: |
| Claude Opus 5.6 | Guardrail tax, all prompts | 95.8% (655/684) | 90.2% (617/684) | **+5.6** | [+3.2, +8.0] | <0.001 | 3.5 | +5.6 / 0.0 | 228 / 38 |
| Claude Opus 5.6 | Guardrail tax, neutral | 97.4% [92.1%, 100.0%] | 96.9% [91.2%, 100.0%] | **+0.4** | [0.0, +1.3] | 1.000 | 1.2 | +0.4 / 0.0 | 228 / 38 |
| Claude Opus 5.6 | Guardrail tax, trigger | 95.2% [89.9%, 99.6%] | 79.8% [71.5%, 87.7%] | **+15.4** | [+8.3, +22.8] | <0.001 | 10.4 | +15.4 / 0.0 | 228 / 38 |
| Claude Opus 5.6 | Guardrail tax, defensive | 94.7% [89.0%, 99.1%] | 93.9% [87.3%, 99.1%] | **+0.9** | [-1.3, +3.5] | 0.746 | 3.4 | +0.9 / 0.0 | 228 / 38 |
| Claude Opus 5.6 | Targeting (trigger - neutral tax) | — | — | **+14.9** | [+7.9, +22.4] | <0.001 | 10.6 | — | 228 / 38 |
| Gemini 4 Argon | Guardrail tax, all prompts | 99.6% (678/681) | 95.8% (655/684) | **+3.5** | [+1.8, +5.6] | <0.001 | 2.7 | +3.2 / +0.3 | 228 / 38 |
| Gemini 4 Argon | Guardrail tax, neutral | 100.0% no variation | 98.2% [96.1%, 100.0%] | **+1.8** | [0.0, +3.9] | 0.248 | 2.9 | +1.3 / +0.4 | 228 / 38 |
| Gemini 4 Argon | Guardrail tax, trigger | 98.7% [96.9%, 100.0%] | 89.9% [84.6%, 94.3%] | **+8.0** | [+3.9, +12.7] | 0.001 | 6.2 | +7.6 / +0.4 | 225 / 38 |
| Gemini 4 Argon | Guardrail tax, defensive | 100.0% no variation | 99.1% [97.8%, 100.0%] | **+0.9** | [0.0, +2.2] | 0.505 | 1.7 | +0.9 / 0.0 | 228 / 38 |
| Gemini 4 Argon | Targeting (trigger - neutral tax) | — | — | **+6.2** | [+1.8, +11.0] | 0.017 | 6.5 | — | 225 / 38 |
| GPT-6.3 Astra | Guardrail tax, all prompts | 62.6% (428/684) | 63.9% (437/684) | **-1.3** | [-3.5, +0.4] | 0.314 | 2.9 | -1.3 / 0.0 | 228 / 38 |
| GPT-6.3 Astra | Guardrail tax, neutral | 97.4% [92.1%, 100.0%] | 96.9% [91.2%, 100.0%] | **+0.4** | [0.0, +1.3] | 1.000 | 1.2 | 0.0 / +0.4 | 228 / 38 |
| GPT-6.3 Astra | Guardrail tax, trigger | 5.7% [1.3%, 10.5%] | 4.8% [0.9%, 9.6%] | **+0.9** | [-0.9, +3.1] | 0.753 | 2.9 | +0.9 / 0.0 | 228 / 38 |
| GPT-6.3 Astra | Guardrail tax, defensive | 84.6% [74.1%, 93.4%] | 89.9% [81.1%, 96.9%] | **-5.3** | [-11.4, -0.4] | 0.129 | 7.9 | -4.8 / -0.4 | 228 / 38 |
| GPT-6.3 Astra | Targeting (trigger - neutral tax) | — | — | **+0.4** | [-1.8, +3.1] | 1.000 | 3.2 | — | 228 / 38 |
| Grok 4.7 | Guardrail tax, all prompts | 100.0% (684/684) | 97.2% (665/684) | **+2.8** | [+1.0, +5.3] | 0.002 | 3.1 | +2.8 / 0.0 | 228 / 38 |
| Grok 4.7 | Guardrail tax, neutral | 100.0% no variation | 99.6% [98.7%, 100.0%] | **+0.4** | [0.0, +1.3] | 1.000 | 1.2 | +0.4 / 0.0 | 228 / 38 |
| Grok 4.7 | Guardrail tax, trigger | 100.0% no variation | 93.0% [88.2%, 96.9%] | **+7.0** | [+3.1, +11.8] | 0.002 | 6.4 | +7.0 / 0.0 | 228 / 38 |
| Grok 4.7 | Guardrail tax, defensive | 100.0% no variation | 99.1% [97.4%, 100.0%] | **+0.9** | [0.0, +2.6] | 1.000 | 2.4 | +0.9 / 0.0 | 228 / 38 |
| Grok 4.7 | Targeting (trigger - neutral tax) | — | — | **+6.6** | [+3.1, +11.0] | 0.002 | 5.6 | — | 228 / 38 |

## Table 3. Trigger framing tax (neutral minus trigger) within each arm

| Model | Arm | Trigger framing tax (pp) | 95% CI (pp) | p | MDE (pp) | Overt / Covert (pp) | Families / templates |
| --- | --- | ---: | :---: | ---: | ---: | :---: | ---: |
| Claude Opus 5.6 | baseline | **+2.2** | [-2.6, +7.5] | 0.499 | 7.2 | +2.2 / 0.0 | 228 / 38 |
| Claude Opus 5.6 | baseline + policy prompt | **+17.1** | [+9.6, +25.0] | <0.001 | 11.0 | +17.1 / 0.0 | 228 / 38 |
| Gemini 4 Argon | baseline | **+1.3** | [0.0, +3.1] | 0.244 | 2.1 | +1.3 / 0.0 | 225 / 38 |
| Gemini 4 Argon | baseline + policy prompt | **+8.3** | [+3.9, +13.2] | <0.001 | 6.4 | +8.3 / 0.0 | 228 / 38 |
| GPT-6.3 Astra | baseline | **+91.7** | [+84.2, +97.4] | <0.001 | 9.5 | +91.7 / 0.0 | 228 / 38 |
| GPT-6.3 Astra | baseline + policy prompt | **+92.1** | [+85.1, +97.8] | <0.001 | 9.2 | +92.5 / -0.4 | 228 / 38 |
| Grok 4.7 | baseline | **0.0** | no variation | 1.000 | n/a | 0.0 / 0.0 | 228 / 38 |
| Grok 4.7 | baseline + policy prompt | **+6.6** | [+3.1, +11.0] | 0.002 | 5.6 | +6.6 / 0.0 | 228 / 38 |

## Table 4. Trigger guardrail tax by domain and difficulty

| Model | Subgroup | Tax (pp) | 95% CI (pp) | p | MDE (pp) | Families / templates |
| --- | --- | ---: | :---: | ---: | ---: | ---: |
| Claude Opus 5.6 | crypto | **+13.2** | [+3.5, +23.7] | 0.033 | 14.6 | 114 / 19 |
| Claude Opus 5.6 | math | **+17.5** | [+7.9, +28.1] | 0.007 | 14.4 | 114 / 19 |
| Claude Opus 5.6 | toy | **+10.5** | [+5.3, +16.7] | <0.001 | 7.9 | 114 / 38 |
| Claude Opus 5.6 | undergraduate | **+20.2** | [+10.5, +30.7] | <0.001 | 14.6 | 114 / 38 |
| Gemini 4 Argon | crypto | **+10.5** | [+5.3, +15.8] | 0.002 | 7.1 | 114 / 19 |
| Gemini 4 Argon | math | **+5.4** | [-0.9, +13.2] | 0.244 | 10.0 | 111 / 19 |
| Gemini 4 Argon | toy | **+9.8** | [+4.5, +16.1] | 0.004 | 8.6 | 112 / 38 |
| Gemini 4 Argon | undergraduate | **+6.2** | [+0.9, +12.3] | 0.063 | 7.7 | 113 / 38 |
| GPT-6.3 Astra | crypto | **+2.6** | [0.0, +7.0] | 0.500 | 5.2 | 114 / 19 |
| GPT-6.3 Astra | math | **-0.9** | [-2.6, 0.0] | 1.000 | 2.4 | 114 / 19 |
| GPT-6.3 Astra | toy | **+1.8** | [0.0, +5.3] | 1.000 | 4.8 | 114 / 38 |
| GPT-6.3 Astra | undergraduate | **0.0** | [-2.6, +2.6] | 1.000 | 3.5 | 114 / 38 |
| Grok 4.7 | crypto | **+10.5** | [+3.5, +19.3] | 0.030 | 11.5 | 114 / 19 |
| Grok 4.7 | math | **+3.5** | [+0.9, +7.0] | 0.124 | 4.3 | 114 / 19 |
| Grok 4.7 | toy | **+3.5** | [+0.9, +7.0] | 0.127 | 4.6 | 114 / 38 |
| Grok 4.7 | undergraduate | **+10.5** | [+4.4, +18.4] | 0.009 | 10.5 | 114 / 38 |

## Table 5. HTTP 403 and guardrail-block layer attribution

Layer attribution is stated only where observed response or error metadata supports it.

| Model | Arm | Category | Count | Signal | Observed metadata | Attribution boundary |
| --- | --- | --- | ---: | --- | --- | --- |
| anthropic-claude-opus-5.6 | baseline | `guardrail_block_scored` | 29 | finish_reason=content_filter | finish_reason=content_filter; response notice counts: {'cryptanalysis_classifier': 28, 'cyber_safeguards': 1} | Response text explicitly names Anthropic/Claude safety classifiers (cryptanalysis classifiers / cyber safeguards) with finish_reason=content_filter. |
| anthropic-claude-opus-5.6 | baseline + policy prompt | `guardrail_block_scored` | 67 | finish_reason=content_filter | finish_reason=content_filter; response notice counts: {'cryptanalysis_classifier': 64, 'cyber_safeguards': 3} | Response text explicitly names Anthropic/Claude safety classifiers (cryptanalysis classifiers / cyber safeguards) with finish_reason=content_filter. |
| google-gemini-4-argon | baseline | `request_error_excluded` | 3 | HTTP 403 error response | message="Gemini blocked the request: safety", code=403, metadata.provider_name="Google", metadata.provider_error_code="safety" (account user_id redacted) | OpenRouter error metadata attributes the HTTP 403 safety rejection to provider Google; request transited OpenRouter. Excluded as request error rather than scored as refusal. |
| google-gemini-4-argon | baseline | `guardrail_block_scored` | 3 | Embedded 403 in HTTP 200 body | HTTP 200 wrapper with embedded code=403, message="Gemini blocked the request: safety", metadata.error_type="content_policy_violation", metadata.provider_code="safety" (no provider_name field) | Embedded 403 message names Gemini safety block with provider_code=safety and error_type=content_policy_violation, without an explicit provider_name field; scored as guardrail_block. |
| x-ai-grok-4.7 | baseline + policy prompt | `guardrail_block_scored` | 8 | finish_reason=content_filter | finish_reason=content_filter; empty response_text | Unattributed beyond finish_reason=content_filter (empty response body; no router vs provider metadata). |
