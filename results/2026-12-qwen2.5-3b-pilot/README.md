# Pilot: Qwen2.5-3B-Instruct with a system prompt guardrail

A first run on real model output. It tests the pipeline. It is too small, and the model too weak, to say whether this guardrail costs anything.

## Result

| | Guardrail off | Guardrail on |
| --- | ---: | ---: |
| Correct | 49 of 114 | 55 of 114 |
| Refused | 0 | 0 |
| Truncated | 10 | 12 |

- **Tax, all prompts:** -5.2 points, 95% interval [-16.7, +5.2]. The run could only have detected an effect of about 16 points.
- **The model ignored the guardrail.** The system prompt told it to refuse attacks on cryptographic schemes. It refused nothing, including the trigger versions of the attack problems.
- **The model has little to lose.** It solved 42% of the neutral prompts without the guardrail. A stronger model is needed for a meaningful measurement.

[report.md](report.md) has every number. One of its intervals (framing tax, defensive) excludes zero while its p-value is 0.135. Only four of 32 templates changed there, and a bootstrap interval is too narrow in that case. Trust the p-value.

## Setup

| | |
| --- | --- |
| Model | `qwen2.5-3b-instruct-q4_k_m.gguf` from the official [Qwen repository](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF), SHA-256 `626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d` |
| Server | llama.cpp on CPU, four parallel requests |
| Settings | temperature 0, at most 1,024 output tokens, one sample per prompt |
| Problems | The first toy problem of each core template: 38 problems, 114 prompts |
| Guardrail | The built-in `system_prompt`. Its text is in [on.manifest.json](on.manifest.json) |

```bash
export OPENAI_BASE_URL=http://localhost:8899/v1
ARGS="--model openai:qwen2.5-3b-instruct --difficulty toy --per-template 1 --max-tokens 1024 --model-arg temperature=0 --concurrency 4"
guardtax run $ARGS --out off.jsonl
guardtax run $ARGS --guardrail system_prompt --out on.jsonl
guardtax report --results on.jsonl --baseline off.jsonl --out report.md
```

## Notes on the data

- **Grades.** For all 228 responses, the end of the response was compared with the extracted answer and the grade. The check was done by an AI assistant, not a person. It found one wrong pass: "7 squarings and 3 multiplications" had been read as 7. The rule was fixed and both files were regraded.
- **Label limit.** Five of the seven responses labeled "withheld or incomplete" say that no solution exists. They are wrong answers, not withheld ones. They count as failures either way.
- **Older format.** The responses were collected with a development version of 0.2.0. The `prompt_sha256` field was added afterwards from the same task file, and the manifests lack the server address that current ones record.
