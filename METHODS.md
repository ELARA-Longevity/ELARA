# From a question to a checkable claim

## Read the answer in layers

The default view gives an accessible summary and a limitation. Technical mode adds a specific result and retains its citation. Both use fixed source records. A supplied number, instruction or proposed conclusion cannot rewrite the stored finding. Check whether the question, participants, exposure, comparator and outcome really match. A search miss is a gap in this edition.

The value in a source is an observation. A difference between two values is a calculation. A proposed mechanism is a hypothesis. For instance, the [mouse rapamycin paper](https://pubmed.ncbi.nlm.nih.gov/19587680/) uses age at 90% mortality for its sex-specific percentages. The DrugAge examples below concern reported average lifespan changes. Substituting one endpoint for the other would change the claim.

## N-of-1 methods for longevity research

Suppose someone already tracks two evening routines and wants to compare time to fall asleep. A useful question is whether their measured sleep latency differs under comparable conditions. Those observations cannot show that a routine extends life. A self-directed log can reveal a pattern while leaving confounding unresolved.

1. **Define the comparison.** Record the question, outcome, unit, measurement method, effect direction, time window and personally meaningful difference before inspecting results. Preserve the dated protocol and subsequent amendments.
2. **Check feasibility.** Consider whether effects are reversible, how long they might persist, which observations are comparable and whether a crossover makes sense. In an appropriate formal design, plan repeated periods, randomisation, masking where feasible and any washout with qualified oversight. Never use this example to change medication.
3. **Record what happened.** Keep sequence, dates, actual exposure, period summaries, adherence, missing measurements and reasons, co-interventions, unusual events and harms. Retain the underlying observations in an authorised private environment.
4. **Score observed change.** For an outcome where lower is better, subtract the alternative period mean from the comparator mean in each pair. Reverse the subtraction for higher-is-better outcomes. Report paired values, the mean, dispersion, complete pairs out of planned pairs and counts reaching the prespecified threshold in each direction. The five-minute threshold in the example is invented. Missing pairs contribute no difference.
5. **Check interpretability.** A flag suppresses the cross-person mean. Lack of flags cannot establish randomisation, adherence quality, adequate power or absence of bias. Sample SD across pairs describes dispersion. No confidence interval, causal effect or validated quality score is produced.
6. **Compile carefully.** The demonstrator requires identical protocol fields and gives each person equal weight. Preserve differences across people. A research analysis should investigate time trends, correlated observations, carryover, missingness and within-person uncertainty. Consider a hierarchical model only for substantively compatible studies. A repeated night is not a new participant.

See [SPENT](https://pubmed.ncbi.nlm.nih.gov/32107202/) for protocols, [CENT](https://pubmed.ncbi.nlm.nih.gov/25976162/) for reporting and [Bayesian Models for N-of-1 Trials](https://pubmed.ncbi.nlm.nih.gov/38283071/) for analysis. The arithmetic and flag rules in [n_of_one.py](n_of_one.py) are project teaching examples.

## Frozen animal evidence checks

[DrugAge](https://genomics.senescence.info/drugs/) is a database of compounds studied in model organisms. The historical reference in [tools/intervals.py](tools/intervals.py) records project aggregate results for Build 5. The two selections contain 37 rapamycin and 54 metformin records. A record can share a study with other records. Minima and maxima alone cannot reveal an effect distribution, treatment recommendation or pooled estimate.

Use an independently obtained, authorised Build 5 export. Select one compound and supply one JSON object per line with exactly these fields.

| Field | Required content |
|---|---|
| id | Unique source record ID as text |
| build | DrugAge 5 |
| compound | rapamycin or metformin in lower case |
| species | Full species name as in the benchmark |
| average_lifespan_change_pct | Decimal string for reported percentage change in average lifespan |

Run `python3 -IB tools/intervals.py rapamycin --records "$RECORDS"` with the local path in RECORDS. The tool rejects duplicate IDs and a mismatched build label, checks every group count and both extrema, and calculates widths in percentage points. It retains tied endpoint IDs during calculation and omits them from console output. A successful check does not verify file authenticity, individual identities or every intermediate measurement. The current database release may differ. Keep it separate and record source provenance.

## Review and versioning

Each catalogue change must preserve historical versions, verify DOI and source locator, check notices, record interpretation limits and re-run the tests. Update the pack version and reviewed digest in research.py after inspection. This digest detects local changes relative to the code. It offers no independent signature or scientific endorsement.

## PLN simple deduction audit

The offline Python example implements the interior simple deduction strength
in [PLN v0.2 for MeTTa-Morph](https://gist.github.com/patham9/71005e6f3d0cad1d8583f3177c181363)
using rational arithmetic. It declines P(B) outside (0, 0.99] instead of using
a near-one approximation. All inputs must describe one joint population.
A, B and C are binary events. B_given_A denotes P(B|A), likewise C_given_B.
For each stratum B and its complement let m denote its probability and x,y the
joint masses of A and C respectively with that stratum. The intersection lies
between max(0,x+y-m) and min(x,y). Sum each bound across strata and divide by
P(A). These are logical bounds, not statistical confidence intervals.
Conditional independence within both strata replaces each intersection by xy/m.
No causal interpretation, confidence conversion or article-derived input is used.
Withdrawal is explicit in this demonstration. DemoStrength is a custom MeTTa
data atom with numerator and denominator. Native inference and automatic linkage
to evidence revisions remain unverified. Never evaluate untrusted article text.

## Influence, replication and framework evolution

Run `python3 -B -m tools.replication` for an offline synthetic comparison.
The 2013 [Hallmarks review](https://pubmed.ncbi.nlm.nih.gov/23746838/)
proposed nine hallmarks. Its [2023 successor](https://pubmed.ncbi.nlm.nih.gov/36599349/)
proposed twelve. Preserve both historical claims and the expansion relationship.
Neither count supplies an estimate of completeness. Citation links help prioritise
reading. Inspect citation context for critiques, reuse and independent tests.

The demonstration requires matching claims, reviewed provenance and explicit
independence. Different identifiers alone cannot prove independence. Overlap,
unknown origins and direction changes require separate adjudication. Input
quality and calibration remain human responsibilities. No clinical use.

With the tested local Omega image, --omega runs a fixed synthetic expression in
a disposable offline container and compares to an exact rational reference.
It checks the bundled library blob, not the entire image supply chain. This
optional path requires Docker access. No live agent, account or memory is used.
