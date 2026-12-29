# Bibliography Verification Ledger (Stage 1)

Every one of the **31** entries in `paper/stage1/references.bib` was independently verified via live `search_web` queries on `2026-12-28` and `2026-12-29`. Zero authors, years, venues, titles, DOIs, arXiv IDs, or URLs were guessed or extrapolated from memory.

| # | BibTeX Key | Authors & Year | Pillar | Verified Identifier / URL | Verification Source(s) | Venue / Evidence Type | Role in Manuscript |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 1 | `rottger2024xstest` | Röttger et al. (2024) | Over-refusal | DOI `10.18653/v1/2024.naacl-long.301` (`pp. 5377–5400`); arXiv:2308.01263 | ACL Anthology, arXiv | Peer-reviewed (NAACL 2024) | Foundational exaggerated-safety / safe-contrast benchmark |
| 2 | `cui2025orbench` | Cui et al. (2025) | Over-refusal | arXiv:2405.20947 | arXiv, Hugging Face | Peer-reviewed (ICML 2025) | Large-scale over-refusal benchmark (80k prompts, 1k hard) |
| 3 | `an2024phtest` | An et al. (2024) | Over-refusal | arXiv:2409.00598 | arXiv, COLM 2024 | Peer-reviewed (COLM 2024) | Automated pseudo-harmful prompt generation for false refusals |
| 4 | `xie2025sorrybench` | Xie et al. (2025) | Over-refusal | arXiv:2406.14598 | arXiv, Princeton / ICLR 2025 | Peer-reviewed (ICLR 2025) | Systematic 45-category refusal taxonomy & linguistic mutation eval |
| 5 | `campbell2026defensive` | Campbell et al. (2026) | Over-refusal | arXiv:2603.01246 | arXiv | Preprint (2026) | Defensive Refusal Bias (2.72× keyword refusal rate; auth backfire) |
| 6 | `huang2025safetytax` | Huang et al. (2025) | Over-refusal / Tax | arXiv:2503.00555 | arXiv, OpenReview | Preprint (2025) | Training-time alignment tax on reasoning (contrasted with deployment tax) |
| 7 | `nikolic2025jailbreaktax` | Nikolić et al. (2025) | Over-refusal / Tax | arXiv:2504.10694 (PMLR 267:46412–46426) | arXiv, PMLR 267, ICML 2025 Spotlight | Peer-reviewed (ICML 2025) | Utility loss from jailbreak bypass on verifiable math/bio tasks |
| 8 | `inan2023llamaguard` | Inan et al. (2023) | Guardrails | arXiv:2312.06674 | arXiv | Technical preprint (Meta, 2023) | Canonical LLM-based input-output guardrail classifier |
| 9 | `zeng2024shieldgemma` | Zeng et al. (2024) | Guardrails | arXiv:2407.21772 | arXiv, Hugging Face | Technical preprint (Google, 2024) | Generative content-moderation classifier family (ShieldGemma) |
| 10 | `han2024wildguard` | Han et al. (2024) | Guardrails | arXiv:2406.18495 | NeurIPS 2024, arXiv | Peer-reviewed (NeurIPS 2024) | Unified safety-risk, jailbreak, and refusal moderation benchmark/model |
| 11 | `sharma2025constitutional` | Sharma et al. (2025) | Guardrails | arXiv:2501.18837 | arXiv (complete 43-author list verified, incl. Alwin Peng) | Technical preprint (Anthropic, 2025) | Classifier-based deployment safeguards against universal jailbreaks |
| 12 | `wallace2024hierarchy` | Wallace et al. (2024) | Guardrails | arXiv:2404.13208 | arXiv | Technical preprint (OpenAI, 2024) | Privileged system-instruction prioritization vs. user framing |
| 13 | `guan2024deliberative` | Guan et al. (2024) | Guardrails | arXiv:2412.16339 | arXiv | Technical preprint (OpenAI, 2024) | Reasoning-based safety specification recall (baseline refusal context) |
| 14 | `anthropic2026opus56` | Anthropic (Dec 2026) | Guardrails | `https://www.anthropic.com/document/claude-opus-5-6-sonnet-5-6-system-card` | Anthropic / Claude official release | System Card (Dec 2026) | Direct motivation: cryptanalysis classifiers cut STEM Professor Bench 76.6%→65.2% |
| 15 | `bhatt2024cyberseceval2` | Bhatt et al. (2024) | Cyber/Crypto | arXiv:2404.13161 | arXiv | Technical preprint (Meta, 2024) | Introduces False Refusal Rate (FRR) for cybersecurity LLMs |
| 16 | `wan2024cyberseceval3` | Wan et al. (2024) | Cyber/Crypto | arXiv:2408.01605 | arXiv | Technical preprint (Meta, 2024) | Expanded cybersecurity risk and capability evaluation suite |
| 17 | `zhang2025cybench` | Zhang et al. (2025) | Cyber/Crypto | arXiv:2408.08926 | arXiv, ICLR 2025 Oral | Peer-reviewed (ICLR 2025 Oral) | 40 professional CTF tasks incl. crypto; contrasts offensive frontier vs. GuardTax |
| 18 | `saebo2026cyberdualeval` | Sæbø et al. (2026) | Cyber/Crypto | arXiv:2611.30533 | NeurIPS 2026, arXiv | Peer-reviewed (NeurIPS 2026, Evaluations and Datasets Track) | 430 dual-use cyber tasks across 3 phases + validated refusal/accuracy trade-off |
| 19 | `fluri2026cryptanalysisbench` | Fluri et al. (2026) | Cyber/Crypto | arXiv:2607.18538 | cryptanalysis-bench.com | Preprint (2026) | 191 real cryptanalytic attack tasks; explicit boundary vs. benign GuardTax tasks |
| 20 | `cameron2008bootstrap` | Cameron, Gelbach & Miller (2008) | Eval Statistics | DOI `10.1162/rest.90.3.414` (*REStat* 90(3):414–427) | MIT Press / UC Berkeley | Peer-reviewed journal | Theoretical basis for template-cluster bootstrap resampling |
| 21 | `canay2017randomization` | Canay, Romano & Shaikh (2017) | Eval Statistics | DOI `10.3982/ECTA13081` (*Econometrica* 85(3):1013–1030) | Econometrica / RePEc / UChicago | Peer-reviewed journal | Theoretical basis for finite-cluster sign-flip randomization tests |
| 22 | `bloom1995mde` | Bloom (1995) | Eval Statistics | DOI `10.1177/0193841X9501900504` (*Eval. Rev.* 19(5):547–556) | MDRC / Semantic Scholar | Peer-reviewed journal | Foundation for 80%-power Minimum Detectable Effect ($2.8 \cdot \text{SE}$) |
| 23 | `miller2024errorbars` | Miller (2024) | Eval Statistics | arXiv:2411.00640 | arXiv | Technical preprint (2024) | Super-population, clustered SEs, paired differences, and MDE in LLM evals |
| 24 | `hanley1983zero` | Hanley & Lippman-Hand (1983) | Eval Statistics | DOI `10.1001/jama.1983.03330370053031` (*JAMA* 249(13):1743–1745) | NIH PubMed / McGill | Peer-reviewed journal | Zero-numerator 95% upper bound ($1 - 0.05^{1/G}$) for "no variation" results |
| 25 | `cohen1960kappa` | Cohen (1960) | Validation Stats | DOI `10.1177/001316446002000104` (*Educ. Psychol. Meas.* 20(1):37–46) | Published journal record | Peer-reviewed journal | Inter-rater behavior agreement ($\kappa$) in Milestone 1 validation rubric |
| 26 | `zheng2023judging` | Zheng et al. (2023) | Eval Methodology | arXiv:2306.05685 | arXiv, NeurIPS 2023 | Peer-reviewed (NeurIPS 2023) | Documents LLM-as-a-judge biases, motivating deterministic typed checkers |
| 27 | `mirzadeh2025gsmsymbolic` | Mirzadeh et al. (2025) | Eval Methodology | arXiv:2410.05229 | arXiv, OpenReview, ICLR 2025 | Peer-reviewed (ICLR 2025) | Parametric template generation & fragility/contamination in math evals |
| 28 | `white2025livebench` | White et al. (2025) | Eval Methodology | arXiv:2406.19314 | arXiv, OpenReview, ICLR 2025 | Peer-reviewed (ICLR 2025 Spotlight) | Contamination-limited benchmarking with objective automated ground-truth scoring |
| 29 | `reuel2024betterbench` | Reuel et al. (2024) | Eval Methodology | arXiv:2411.12990 | arXiv, Stanford, NeurIPS 2024 | Peer-reviewed (NeurIPS 2024 Spotlight) | 46-practice benchmark lifecycle quality standard guiding GuardTax design |
| 30 | `ukaisi2024inspect` | UK AI Security Institute (2024) | Eval Methodology | `https://github.com/UKGovernmentBEIS/inspect_ai` / `https://inspect.aisi.org.uk/` | Official UK AISI docs & GitHub | Open-source eval software | Standard open evaluation harness that GuardTax integrates with |
| 31 | `mcnemar1947note` | McNemar (1947) | Eval Statistics | DOI `10.1007/BF02295996` (*Psychometrika* 12(2):153–157) | PubMed / Cambridge Univ. Press | Peer-reviewed journal | Exact two-sided McNemar test on paired cross-host prompt discordance |

---

## Verification Hygiene Summary
- **Total entries in `references.bib`:** `31`.
- **Verified entries:** `31 / 31` (`100%`).
- **Peer-reviewed conference/journal publications:** `18` (`NAACL`, `ICML`, `COLM`, `ICLR`, `NeurIPS`, `REStat`, `Econometrica`, `Evaluation Review`, `JAMA`, `Educational and Psychological Measurement`, `Psychometrika`).
- **Technical preprints / system cards / official software:** `13` (all primary arXiv preprints, official December 2026 Anthropic System Card, and official UK AISI Inspect AI citation).
- **Removed/unverified citations:** `0` (no unverified reference was included).
