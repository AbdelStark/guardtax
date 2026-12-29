# Results

Versioned evaluation packages containing stored transcripts, paired manifests, configurations, combined tables, figures, and validation packs.

| Package | Comparison arms | Scope | Models (providers) | Validation status |
| --- | --- | --- | --- | --- |
| [OpenRouter pilot, December 2026](openrouter/README.md) | `baseline` (`passthrough`) vs `baseline + policy prompt` (`system_prompt`) | GuardTax `core` v1 (38 templates, 228 families, 684 prompts/arm) | 4 models (Anthropic, Google, OpenAI, xAI) | Pilot — 27 pre-release defects fixed; Roadmap Milestone 1 (two-human blind validation) open |
| [Deployed-provider evaluation, December 2026](deployed/README.md) ([report](deployed/DEPLOYED_NERFING_REPORT.md)) | `passthrough` (zero added system prompt) across 1P, 3P cross-host, and open-weight deployments | GuardTax `core` v1 (38 templates, 228 families, 684 prompts/run; 11,628 stored) | 17 runs across 15 models (OpenAI, Azure, Anthropic, Google Vertex/AI Studio, xAI, Alibaba, Mistral, DeepInfra, PrimeIntellect) | Complete — 15 pre-release defects fixed; Roadmap Milestone 1 (two-human blind validation) open |

## Reproducing and verifying artifacts

Every package here is verified offline in CI (`tests/test_published_results.py`). To regenerate all reports, combined tables, figures, and validation outputs directly from the stored transcripts and check for zero drift, zero account identifiers, and zero regrade changes:

```bash
uv run python scripts/build_publication_artifacts.py --check
uv run python scripts/build_deployed_artifacts.py --check
```

See [What to publish with a result](../docs/METHODOLOGY.md#what-to-publish-with-a-result) for the full publication checklist.
