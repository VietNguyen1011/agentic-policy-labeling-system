# EDA (dev split only)

Rows: 17480 · fraud rate 4.382%

## Tokens per field (cl100k_base, approximate)

| field | mean | p50 | p95 |
|---|---|---|---|
| title | 5 | 4 | 12 |
| company_profile | 126 | 106 | 343 |
| description | 236 | 195 | 569 |
| requirements | 111 | 85 | 311 |
| benefits | 45 | 10 | 199 |
| **all text fields** | 522 | 469 | 1030 |

## Fraud rate by signal (dev split)

| signal | share of postings | fraud rate when present | lift vs base |
|---|---|---|---|
| contact_tokens | 36.4% | 5.5% | 1.2x |
| messaging_terms | 2.2% | 1.0% | 0.2x |
| fee_terms | 1.5% | 8.2% | 1.9x |
| money_handling_terms | 0.8% | 0.0% | 0.0x |
| comp_pattern | 5.8% | 17.9% | 4.1x |
| no_company_profile | 18.2% | 16.3% | 3.7x |
| no_logo | 20.2% | 14.5% | 3.3x |
| no_salary | 84.1% | 3.9% | 0.9x |
| telecommuting | 4.3% | 7.9% | 1.8x |

Reading: missing fields (no logo, no company profile) carry real lift but are common among
legitimate postings too — weak signals, consistent with guidance G3. They feed the router's
risk score only; they never label.
