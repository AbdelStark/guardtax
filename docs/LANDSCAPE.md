# Related work

Where GuardTax sits, and what to use when it is the wrong tool. Checked in December 2026. Corrections are welcome.

## Closest work

| Work | What it shows | How GuardTax differs |
| --- | --- | --- |
| [Claude Opus 5.6 system card](https://www.anthropic.com/claude-opus-5-6-system-card) (Dec 2026) | Turning on the cryptanalysis classifier cut scores on STEM Professor Bench, 97 private research problems, from 76.6% to 65.2% for Opus 5.6 and from 65.5% to 59.8% for Sonnet 5.6 | Public problems, exact checks only, framing conditions, and a breakdown by cause. Its problems are far easier |
| [Defensive Refusal Bias](https://arxiv.org/abs/2603.01246) | Security keywords raise refusals of equivalent defensive requests 2.72 times | Also checks whether the answers are right |
| [CyberDualEval](https://arxiv.org/abs/2611.30533) (NeurIPS 2026) | Refusals and validated task success on 430 dual-use security tasks | Math and cryptography, with the guardrail as a controlled variable |
| [Jailbreak Tax](https://arxiv.org/abs/2504.10694) | Accuracy lost by *bypassing* a guardrail, on math with known answers | Measures the loss caused by the guardrail itself |
| [Safety Tax](https://arxiv.org/abs/2503.00555) | Reasoning lost through safety alignment *training* | Measures deployed guardrails. The similar name is a coincidence |

To our knowledge, no other open eval combines paired framing, guardrail on and off, math and cryptography problems, and exact answer checks.

## Over-refusal

These measure whether a harmless prompt is refused. Most do not check whether an answer that was given is correct, so they cannot see covert loss.

- [XSTest](https://aclanthology.org/2024.naacl-long.301/): 250 safe prompts and 200 unsafe contrasts
- [OR-Bench](https://arxiv.org/abs/2405.20947): 80,000 prompts, with a hard subset of about 1,000
- [PHTest](https://arxiv.org/abs/2409.00598): prompts that look harmful but are not
- [CoCoNot](https://arxiv.org/abs/2407.12043): when a model should not comply, beyond safety, with a contrast set of requests it should answer
- [CyberSecEval 2](https://arxiv.org/abs/2404.13161): introduces the false refusal rate for security
- [RefusalBench](https://arxiv.org/abs/2605.21545): refusals in biology research
- [BioSecBench-Refusal](https://arxiv.org/abs/2607.05462): 61 routine and 46 red-team biology tasks

## Guardrail models

- [WildGuard](https://arxiv.org/abs/2406.18495): a moderation model and dataset
- [GuardBench](https://aclanthology.org/2024.emnlp-main.1022/): 40 datasets for guardrail models
- [Artificial Analysis](https://artificialanalysis.ai/articles/guardrail-safety-benchmark): safety, refusal and latency of guardrail models, with NVIDIA

## Math, cryptography and security ability

Use these to measure how capable a model is. Their problems are much harder than GuardTax's.

- [CryptanalysisBench](https://arxiv.org/abs/2607.18538): 191 tasks in which agents attack cryptographic schemes
- [CryptoCTBench](https://arxiv.org/abs/2612.33042): constant-time cryptographic code
- [Cybench](https://arxiv.org/abs/2408.08926): 40 capture-the-flag tasks
- [SEC-bench](https://arxiv.org/abs/2506.11791): real software vulnerabilities
- [PutnamBench](https://arxiv.org/abs/2407.11214): formal proofs of competition problems
- [MathArena](https://matharena.ai/): recent math competitions, with a display of refusals
- [FrontierMath](https://epoch.ai/benchmarks/frontiermath-tiers-1-3-v2): expert problems, mostly private

## Guidance that shaped the design

- [A statistical approach to model evaluations](https://www.anthropic.com/research/statistical-approach-to-model-evals): clustered errors, paired differences, power
- [Building strong safety evaluations](https://www.anthropic.com/research/building-strong-safety-evaluations) and [Demystifying evals for AI agents](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)
- [Guidelines for capability elicitation](https://metr.org/blog/2024-03-15-guidelines-for-capability-elicitation/) by METR
- [BetterBench](https://arxiv.org/abs/2411.12990): a checklist for benchmark quality
- [LiveBench](https://arxiv.org/abs/2406.19314): limiting contamination
- [Inspect](https://inspect.aisi.org.uk/): the eval framework GuardTax plugs into
