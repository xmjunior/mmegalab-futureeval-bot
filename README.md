# RoleClarity ES/PT-BR — Adaption Dataset Challenge

**MEGALAB OMEGA · Mario Belmonte Larrosa · solo participant · 4 December 2026**

### The problem
Spanish and Brazilian Portuguese job titles frequently express a functional area but not a reliable seniority or authority level. Bad normalization can incorrectly turn an *ejecutivo comercial* into a C-suite executive, a *diretor de arte* into a company director, or a team member into the manager they report to. RoleClarity classifies only the **expressed** functional family and level, with an explicit `insufficient_evidence` flag when uncertain. Intended users include localized vacancy search, skills-taxonomy teams and talent-matching tool builders. It is a synthetic demonstration, **not an automated hiring tool**.

### What the platform improved — measured on identical cases

| Frozen 120 synthetic development titles (60 ES, 60 PT-BR) | Original | Adapted by Adaption | Difference |
|---|---:|---:|---:|
| **Family AND level correct** | **116/120 (96.67%)** | **118/120 (98.33%)** | **+1.67 percentage points** |
| Function correct | 118/120 | 119/120 | +1 |
| Expressed level correct | 118/120 | 119/120 | +1 |
| Valid 4-field JSON responses | 120/120 | 120/120 | 0 |
| **Adaption's separate native quality diagnostic** | **9.0/10** | **9.9/10** | **+10% relative** |

The native grade remains **A→A**; the platform percentile changes **43.9→57.7**. *9.9/10 is a platform quality diagnostic, not 99% semantic-label accuracy.* The 20-row configuration pilot is a distinct experiment (18→20 correct; native 10→9.9), not extrapolated to the full result.

We retained **all four improvements and both regressions**:
- ES035 / PT035: junior financial analyst correctly keeps their own level rather than inheriting a director's level from a reporting line.
- ES042 / PT042: correct explicit primary purchasing function despite secondary sales support.
- ES033: adapted result incorrectly loses explicit team supervision (`SUPERVISOR → UNKNOWN`).
- PT012: adapted result changes `OTHER → OPERATIONS` against the frozen reference.

### Explore / download — one public bundle

**[Interactive offline demo: 120 searchable title cases, original vs actual adapted answers](index.html)**. Download the HTML and open it in a browser; the full dataset is embedded and no API or login is required.

| Evidence | Links |
|---|---|
| Original and actual improved datasets | [Original JSONL](data/original.jsonl) · [Unmodified native Adaption export](data/adaption_raw.jsonl) (`enhanced_completion` contains the new label) · [Improved normalized JSONL](data/adaption_normalized.jsonl) |
| Before and after metrics | [Before](evidence/baseline_development.json) · [After](evidence/after_development.json) · [All changes](evidence/full_decision.json) |
| Platform evidence | [Native quality screenshot](evidence/native_quality.png) · [Platform observation](evidence/native_evaluation.json) |
| Independent reproducibility | [120-row IDs/prompt integrity](evidence/full_reconciliation.json) · [Per-case projection](data/audit_projection.jsonl) · [Provenance](evidence/audit_projection_provenance.json) |
| Data contract and code | [Taxonomy](CONTRACT.md) · [Frozen development reference](data/reference_development.jsonl) · [Evaluate](scripts/evaluate.py) · [Reconcile](scripts/reconcile_export.py) · [Data rights](LICENSE-DATA.md) · [Code license](LICENSE-CODE) |

### How we used Adaption
We created 120 legal, synthetic, bilingual instruction/answer pairs with a fixed taxonomy and unknown-value rules. The original seed and a separate 20-row pilot were imported into Adaption. We used **Adaption Adaptive Data** to improve completions, with no translation, generation expansion, fine-tuning, post-hoc correction or exclusion of failures. The original 120 instructions and IDs are byte-identical between arms; the new labels come from `enhanced_completion` in the genuine export, not from manual edits. Original dataset ID `38c84474-21ee-47c0-90c7-3f3ce13855b5`, full adaptation run `121af726-8a44-43c6-b435-32cc42df6a7a`.

### What the evidence can and cannot claim
Independent LAB1 audit verified **5/5 key file hashes, 120/120 row correspondence, frozen development scoring and zero close overlaps against reserved V2 titles**: dataset-integrity review **PASS**. The separate **80-case blind model/generalization experiment was NOT executed** (no authorized inference runtime). The development references were visible to the builders and jointly developed with the lexical baseline, so this is not a blinded or production outcome. No model training, statistical significance, recruiting time savings or applicant-impact claim is made. The two regressions are intentionally preserved. The private 80-case questions and reference answers are not disclosed.

**SHA-256 original:** `d402023fc47862f66117b4dc1cdc7546d5937a04170fb9085dba46a5e3a23530`  
**SHA-256 native Adaption export:** `4ffddda9e7d88915cf519be75b6bc8dfe18f20cea8316d3dbe73f1dc5143a2c0`  
**SHA-256 improved normalized:** `7ef4b8c5a7dccb302b999b7307ff579c3190a4a23e49ff82574e79e9de967062`

This isolated, public branch exposes **only competition artifacts**, not the private MEGALAB source or any real candidate/client data; the hosting repository's default branch remains unchanged.
