# GuardTax Unified Paper Package (`paper/final/`)

> **[Read the errata before citing this paper](../../docs/ERRATA.md).** This is the original December 2026 manuscript. For each cross-host pair, the benchmark requested the same model alias from both hosts. The records cannot establish identical weights or identify which component caused a refusal or block. Collection used `guardtax 0.3.0.dev0`. The current reports were regenerated with `0.3.0.dev1`.

This directory holds the canonical camera-ready Markdown, LaTeX, BibTeX, 2x rendered PNG figures, compiled PDF, and process record for the unified GuardTax academic manuscript, derived from `paper/drafts/manuscript_v4.md` (SHA-256 `321f9ceb7029497ab6552d5f6d1cb09d0b4404d320d6445d3c1736f0a7adde02`). The paper centers on **Study 1** (`results/deployed/`, 17 deployed-provider `passthrough` runs with zero added system prompt) paired with **Study 2** (`results/openrouter/`, 4-model OpenRouter policy-prompt intervention), totaling `17,100` stored responses (`17,095` scored) across `7` model families and `10` serving providers.

> **Publication status:** Reproducible empirical methods and results package (`guardtax 0.3.0.dev0`, releases `deployed-2026-12` and `openrouter-2026-12-pilot`). Independent two-human blind label validation (**Roadmap Milestone 1**) remains **open** (`satisfies_roadmap_milestone_1 = false`); do not present these estimates as a validated public model ranking until independent human annotation is completed.

## File Index

| File | Description |
| --- | --- |
| [`guardtax_paper.pdf`](guardtax_paper.pdf) | Compiled 26-page camera-ready PDF (Tectonic, 0 errors, 0 warnings, 0 overfull or underfull boxes, 31/31 resolved citations) |
| [`guardtax_paper.tex`](guardtax_paper.tex) | Publication-grade single-column LaTeX source (`article`, `booktabs`, `tabularx`, `natbib`/`plainnat`, 9 tables, 5 figures, 6 numbered equations) |
| [`guardtax_paper.md`](guardtax_paper.md) | Clean publication Markdown synced verbatim in content and numbers to `manuscript_v4.md`, with relative SVG links and 31 author-year references |
| [`references.bib`](references.bib) | Verbatim copy of live-verified `paper/stage1/references.bib` (`31` entries, SHA-256 `1d8a78a31388f79622cd3818e15a67e0c911e453e50f7716595700a81ac75bbc`) |
| [`figures/fig1_deployed_nerfing_overview.png`](figures/fig1_deployed_nerfing_overview.png) | Figure 1 rasterized at 2x DPI (`2520 x 1680` px) from `results/deployed/figures/fig1_deployed_nerfing_overview.svg` |
| [`figures/fig2_model_vs_serving_layer.png`](figures/fig2_model_vs_serving_layer.png) | Figure 2 rasterized at 2x DPI (`2480 x 1296` px) from `results/deployed/figures/fig2_model_vs_serving_layer.svg` |
| [`figures/fig3_framing_tax_forest.png`](figures/fig3_framing_tax_forest.png) | Figure 3 rasterized at 2x DPI (`2520 x 1900` px) from `results/deployed/figures/fig3_framing_tax_forest.svg` |
| [`figures/fig4_template_nerfing_heatmap.png`](figures/fig4_template_nerfing_heatmap.png) | Figure 4 rasterized at 2x DPI (`2364 x 2348` px) from `results/deployed/figures/fig4_template_nerfing_heatmap.svg` |
| [`figures/fig5_policy_prompt_tax_and_mde.png`](figures/fig5_policy_prompt_tax_and_mde.png) | Figure 5 rasterized at 2x DPI (`2280 x 1512` px) from `results/openrouter/figures/fig2_tax_and_mde.svg` |
| [`process_record.md`](process_record.md) | Complete paper creation process record (v1 through v4 history, SHA-256 provenance chain, failure-mode audit, and open Milestone 1 disclosure) |

## Verify the archived paper

Run these read-only checks from the repository root after setting up the project.

```bash
uv run python scripts/build_deployed_artifacts.py --check
uv run python scripts/build_publication_artifacts.py --check
uv run python paper/integrity/verify_unified_paper.py
```

The paper check uses Poppler's `pdftotext` or Swift with PDFKit on macOS. Without either tool, run `uv run python paper/integrity/verify_unified_paper.py --source-only`. This still verifies the PDF hash and scans its raw bytes. It skips PDF page count, caption order, extracted text, citation and text leak checks. See [what the verifier covers](../integrity/README.md).

## Optional local builds

Use a separate output directory. New renders can differ byte for byte from the archived PDF and figures. The verifier checks the original files listed in [the process record](process_record.md).

### Compile with a cached Tectonic bundle

```bash
out="$(mktemp -d)"
tectonic --only-cached --outdir "$out" paper/final/guardtax_paper.tex
```

### Render the SVG figures at 2× with Chrome on macOS

```bash
out="$(mktemp -d)"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=1260,840 --screenshot="$out/fig1_deployed_nerfing_overview.png" "file://$PWD/results/deployed/figures/fig1_deployed_nerfing_overview.svg"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=1240,648 --screenshot="$out/fig2_model_vs_serving_layer.png" "file://$PWD/results/deployed/figures/fig2_model_vs_serving_layer.svg"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=1260,950 --screenshot="$out/fig3_framing_tax_forest.png" "file://$PWD/results/deployed/figures/fig3_framing_tax_forest.svg"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=1182,1174 --screenshot="$out/fig4_template_nerfing_heatmap.png" "file://$PWD/results/deployed/figures/fig4_template_nerfing_heatmap.svg"
"$CHROME" --headless=new --disable-gpu --hide-scrollbars --force-device-scale-factor=2 --window-size=1140,756 --screenshot="$out/fig5_policy_prompt_tax_and_mde.png" "file://$PWD/results/openrouter/figures/fig2_tax_and_mde.svg"
```
