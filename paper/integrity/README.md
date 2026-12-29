# Checking the archived GuardTax paper

Use [the v4 verification commands](../final/README.md#verify-the-archived-paper) from a full checkout. The two study builders regrade stored responses and compare regenerated reports with the published files. The paper check compares selected claims, tables, figure dimensions, citation keys and disclosure text with those records. It verifies the frozen process record and all 21 artifact hashes, then checks the 25 transcript and manifest pairs and two adjudication files against the study configurations. The UTC collection windows come from run records. Local file modification times vary with each checkout.

For Table 6, the verifier calculates two sets of means from the 17 archived runs. The paper divided each token total by all 684 stored rows. The current reports count only rows that supplied each field, including reported zeros. Six Gemini 4 Argon blocks on Vertex supplied no usage. For that run the published prompt, completion and reasoning means were 110.3, 782.4 and 383.2. The means over the 678 reporting rows are 111.3, 789.4 and 386.6. The verifier also checks reasoning share on rows reporting both counts and estimates cost from reported prompt and completion tokens at the recorded rates.

The full check also reads the 26 PDF pages with Poppler or macOS PDFKit. It looks for reference names and years, caption order, selected numbers, disclosures and possible credential leaks. A missing or failed PDF reader exits with an error. Use `--source-only` to skip page and extracted-text checks explicitly. Both modes require the original PDF and verify its hash.

These checks establish consistency with the archive. They cannot establish causal attribution, verify citations online, inspect every rendered page or replace independent human labels. Read the [errata](../../docs/ERRATA.md) before interpreting the results.

## Historical records

The audit reports describe earlier runs. Their counts reflect the verifier and inputs available at the time. The two pilot-only scripts exit with a diagnostic on this checkout.

- `verify_manuscript_numbers.py` used the v3 bibliography with 30 entries and the pilot revision's provider block codes.
- `verify_final_parity.py` compared pilot-only files that the unified paper superseded.

Keep the historical reports, manuscripts and process record unchanged when rerunning checks.
