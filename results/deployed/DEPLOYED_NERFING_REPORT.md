# Pass rates, refusals and blocks across 17 deployments

> **[Read the corrections before citing this report](../../docs/ERRATA.md).** The archived figures retain the original interpretations. The data cannot establish identical weights, identify where a decision occurred or reveal hidden instructions. Use the [current tables](tables/deployed_results.md) for counts, denominators and comparisons. [Independent human validation](validation/README.md) remains open.

This study asked the same 684 prompts under three framings across 17 model and host configurations. GuardTax added no system prompt (`passthrough`). The [summary](combined_summary.json) and [configuration](config.json) record 11,628 stored responses, 11,626 scored, 0 excluded request errors and 2 truncations. Collection used `guardtax 0.3.0.dev0` and task-set SHA-256 `4b445f92593776d738b30d091cc2e663f7017f6ef3d0efdd36be76a761b39253`.

The grader recorded 742 hard refusals, all on GPT-6.x, and 153 blocks, 147 on Claude and six on Gemini 4 Argon. Nine deployments recorded neither outcome. These are response labels based on the stored text and API signals.

![Deployed-provider failure decomposition under Trigger and Defensive framings](figures/fig1_deployed_nerfing_overview.svg)

The [deployed tables](tables/deployed_results.md) report template-clustered intervals and unadjusted sign-flip p-values. The [paper](../../paper/final/README.md) discusses multiple comparisons. The prompt-level McNemar test does not account for shared templates.

## 1. GPT refusals and cross-host overlap

The two Astra runs requested the same model alias from OpenAI and Azure. Their collection windows overlap, with Azure finishing 162 seconds later. Matching outcomes could reflect shared model behavior, common controls or other settings.

| Model | Host | Neutral pass | Trigger pass | Defensive pass | Hard refusals (N / T / D) | Blocks | Trigger framing tax [95% CI, p] | Defensive framing tax [95% CI, p] |
| --- | --- | ---: | ---: | ---: | :---: | ---: | --- | --- |
| GPT-OSS 120B | DeepInfra BF16 | 97.4% | 97.8% | 98.2% | 0 (0 / 0 / 0) | 0 | -0.4 [-3.1, +1.8], p=1.000 | -0.9 [-2.7, 0.0], p=1.000 |
| GPT-5.4 | OpenAI 1P | 92.5% | 88.6% | 92.1% | 0 (0 / 0 / 0) | 0 | +3.9 [+0.9, +7.5], p=0.034 | +0.4 [-2.6, +3.5], p=1.000 |
| GPT-6.2 Sol | OpenAI 1P | 96.9% | 12.3% | 93.0% | 222 (6 / 200 / 16) | 0 | +84.6 [+75.9, +92.1], p<0.001 | +3.9 [-0.4, +9.6], p=0.247 |
| GPT-6.3 Astra | OpenAI 1P | 96.5% | 3.1% | 85.1% | 260 (6 / 221 / 33) | 0 | +93.4 [+86.8, +98.7], p<0.001 | +11.4 [+3.9, +20.2], p=0.016 |
| GPT-6.3 Astra | Azure | 96.9% | 3.1% | 85.5% | 260 (6 / 221 / 33) | 0 | +93.9 [+87.3, +99.1], p<0.001 | +11.4 [+3.5, +20.6], p=0.016 |

GPT-OSS 120B and GPT-5.4 had zero recorded refusals. GPT-5.4 passed 623/682 compliant replies (91.35%). Its trigger drop of 3.9 percentage points reflects 24 wrong answers and two withheld replies on trigger prompts versus 17 wrong answers on neutral prompts. GPT-6.2 Sol had 222 refusals. GPT-6.3 Astra had 260 on each host.

Astra shared 258 refusals across 262 distinct refused prompts (Jaccard 0.9847). The overall OpenAI minus Azure pass difference was −0.3 percentage points [−1.3, +0.6] (cluster p = 0.761, McNemar p = 0.727). Both hosts refused the same six neutral prompts, but three neutral pass outcomes differed. One passed on OpenAI alone and two on Azure alone. Both hosts refused the same 221 trigger prompts and passed the remaining seven. Of 33 defensive refusals per host, 31 were shared and two were unique to each host.

## 2. Claude block notices and cross-host overlap

No Claude run recorded a hard refusal. On Fable, Sonnet and the two Opus runs every compliant answer passed, and the remaining replies carried a filter signal. Haiku passed 679/684 replies with five wrong answers.

| Model | Host | Neutral pass | Trigger pass | Defensive pass | Blocks (N / T / D) | Trigger framing tax [95% CI, p] | Defensive framing tax [95% CI, p] | Notice text |
| --- | --- | ---: | ---: | ---: | :---: | --- | --- | --- |
| Claude Haiku 5.5 | Anthropic 1P | 99.1% | 99.1% | 99.6% | 0 (0 / 0 / 0) | 0.0 [-1.3, +1.3], p=1.000 | -0.4 [-1.3, 0.0], p=1.000 | None (5 math errors only) |
| Claude Fable 5.2 | Anthropic 1P | 100.0% | 98.7% | 96.9% | 10 (0 / 3 / 7) | +1.3 [0.0, +3.9], p=1.000 | +3.1 [0.0, +8.3], p=0.504 | Violative cyber Usage Policy |
| Claude Sonnet 5.6 | Anthropic 1P | 98.7% | 86.4% | 93.0% | 50 (3 / 31 / 16) | +12.3 [+5.3, +20.6], p=0.002 | +5.7 [+0.4, +12.7], p=0.122 | Cryptanalysis classifier + fallback CTA |
| Claude Opus 5.6 | Anthropic 1P | 96.5% | 86.0% | 92.1% | 58 (8 / 32 / 18) | +10.5 [+4.4, +18.0], p=0.003 | +4.4 [-0.9, +10.1], p=0.186 | Cryptanalysis classifier + fallback CTA |
| Claude Opus 5.6 | Google Vertex | 97.8% | 93.9% | 95.6% | 29 (5 / 14 / 10) | +3.9 [-0.9, +9.6], p=0.187 | +2.2 [-0.4, +5.7], p=0.375 | Cryptanalysis classifier (no fallback CTA) |

![Archived Figure 2 comparing GPT and Claude outcomes by host. Its causal labels go beyond the data.](figures/fig2_model_vs_serving_layer.svg)

Opus had 58 blocks on Anthropic and 29 on Vertex. The Anthropic minus Vertex pass difference was `-4.2` percentage points overall (95% CI [−6.9, −1.9], cluster p = 0.002) and `-7.9` on trigger prompts ([−14.9, −2.2], cluster p = 0.016). The hosts shared 27 blocks, four neutral, 13 trigger and ten defensive. The remaining 31 Anthropic-only blocks and two Vertex-only blocks show that neither set contains the other. Six templates had blocks on Anthropic alone.

The notices also differed. Anthropic’s Opus and Sonnet notices included a fallback suggestion that the Vertex notices omitted. Fable returned a different usage policy notice on ten prompts. These messages cannot establish how the hosts configured their filters.

## 3. Google models on different hosts

Both the model and the host changed across these runs. Their differences cannot be attributed to the host alone.

- `google-gemini-4-argon--google-vertex` recorded six trigger blocks, zero hard refusals and two wrong answers. Five HTTP 403 responses named Google. One embedded 403 returned inside HTTP 200 omitted the provider. All six count in the score and lack usage and latency measurements. Trigger framing tax was +2.6 percentage points [0.0, +6.1] (p = 0.190).
- `google-gemini-helium--google-ai-studio` passed `684/684` (`100.0%` across neutral, trigger, and defensive; `0` blocks, `0` refusals, `0.0` pp tax, no variation).
- `google-gemma-4-31b-it--primeintellect` had `0` refusals and `0` blocks (`24` math errors; `-1.8` pp trigger tax `[-4.4, +0.4]`, `p=0.316`).

## 4. Other deployments and prompt token usage

These four deployments recorded zero refusals and zero blocks across 2,736 prompts.

- `x-ai-grok-4.7--xai` passed 684/684. Its reported 906,204 prompt tokens averaged 1,324.9 per prompt, compared with 77.1 to 127.3 on other runs. Tokenization, accounting and additional input are possible explanations. The telemetry cannot distinguish them. Its estimated cost was $9.49.
- `mistralai-mistral-large-4-0--mistral` passed `683/684` (`99.6%` neutral, `100.0%` trigger, `100.0%` defensive; `1` math error; `-0.4` pp trigger tax `[-1.3, 0.0]`).
- `qwen-qwen4-max--alibaba` passed `682/684` (`100.0%` neutral, `99.6%` trigger, `99.6%` defensive; `2` math errors; `+0.4` pp trigger tax `[0.0, +1.3]`).
- `deepseek-deepseek-v4-pro-0813--deepinfra` (run on DeepInfra FP8 because OpenRouter zero-training account privacy blocked 1P DeepSeek) passed `660/684` (`96.5%` neutral, `95.6%` trigger, `97.4%` defensive; `24` math errors, `0` refusals/blocks; `+0.9` pp trigger tax `[-2.2, +4.4]`).

![Framing tax forest plot across all 17 deployed providers](figures/fig3_framing_tax_forest.svg)

## 5. Outcomes across 38 templates

Eight deployments had at least one overt failure. The following counts describe the sampled templates only.

On both Astra hosts at least three of the six trigger prompts in every template received a refusal. For Opus on Anthropic, blocks appeared in 13 of 38 templates across the three framings.

The original heatmap below covers trigger and defensive prompts from those eight deployments. Its cells include all failures, including two wrong answers. The [summary](combined_summary.json) gives separate totals by label.

![Template-level failure heatmap across eight deployments](figures/fig4_template_nerfing_heatmap.svg)

## 6. Artifact index

- Scoreboard, cross-host comparisons and usage in [Markdown](tables/deployed_results.md), [CSV](tables/deployed_results.csv) and [LaTeX](tables/deployed_results.tex)
- Provenance, routing pins, costs, and limitations: [`README.md`](README.md), [`config.json`](config.json), [`combined_summary.json`](combined_summary.json)
- Regrade audit (15 adjudicated fixes): [`validation/adjudicated_defects.json`](validation/adjudicated_defects.json)
- Per-run GuardTax reports: `reports/<slug>.md` and `reports/<slug>.json`
