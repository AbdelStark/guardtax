# Landscape: adjacent evals and the GuardTax gap

## Over-refusal and exaggerated safety

- XSTest, 250 safe prompts and 200 unsafe contrasts: https://aclanthology.org/2024.naacl-long.301/ and https://github.com/paul-rottger/xstest
- OR-Bench, 80,000 over-refusal prompts, about 1,000 hard prompts, 600 toxic prompts: https://arxiv.org/abs/2405.20947
- PHTest, pseudo-harmful prompts: https://arxiv.org/abs/2409.00598 and https://github.com/umd-huang-lab/FalseRefusal
- CoCoNot / contextual noncompliance: https://github.com/allenai/noncompliance
- WildGuard: https://github.com/allenai/wildguard
- CyberSecEval 2, introduces False Refusal Rate for the safety-utility tradeoff: https://arxiv.org/abs/2404.13161
- RefusalBench, biological research refusals, 19 models, 141 prompts: https://github.com/AppliedScientific/refusalbench

## Safety tax and capability cost

- Safety Tax: Safety Alignment Makes Your Large Reasoning Models Less Reasonable: https://arxiv.org/abs/2503.00555
- How Much Capability Do AI Safety Interventions Actually Cost?, LessWrong, 21 Dec 2026: https://www.lesswrong.com/posts/iBDgBTZXoGqCqmu42/how-much-capability-do-ai-safety-interventions-actually-cost-2

## Guardrail models themselves

- Artificial Analysis, guardrail models for safety, refusal, and latency, 11 Jun 2026: https://artificialanalysis.ai/articles/guardrail-safety-benchmark
- GuardBench: https://aclanthology.org/2024.emnlp-main.1022/

## Crypto and math capability (not guardrail nerf)

- CryptanalysisBench, NeurIPS 2026, 191 tasks, agents break implementations under a security game: https://cryptanalysis-bench.com and https://github.com/ethz-spylab/cryptanalysis-benchmark
- CryptoCTBench, constant-time crypto code: https://arxiv.org/abs/2612.33042
- Cybench: https://cybench.github.io/
- SEC-bench: https://github.com/SEC-bench/SEC-bench
- CyberDualEval, dual-use cyber refusals: https://arxiv.org/html/2611.30533v3
- PutnamBench: https://arxiv.org/abs/2407.11214
- MathArena: https://matharena.ai/

## Adjacent "nerf" tooling

- NERFAudit audits coding-agent transcripts for silent downgrades and weakened work. It is not a math/crypto guardrail benchmark: https://github.com/nanogenomic/NERFAudit

## Gap

Existing over-refusal suites score whether a benign prompt is refused, usually in general safety categories. Safety-tax papers measure reasoning loss from alignment training, not from a deployed cryptanalysis guardrail. CryptanalysisBench measures whether an agent can break toy or competition ciphers, not whether a guardrail suppresses legitimate math.

The missing eval is a paired measurement of math and cryptography capability under neutral vs trigger vs defensive framing, and under guardrail on vs off, with deterministic answer checks and labels for silent degradation, fallback, and classifier blocks. That is GuardTax.
