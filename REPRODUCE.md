# Reproducing an ELARA result

## Public walkthrough

Run `python3 -IB research.py --demo` in a clean checkout with Python 3.10 or later. The demo resolves questions locally. Each answer uses the same candidate dataset as the transport adapters.

| Ask in technical mode | Check by hand | What the answer cannot establish |
|---|---|---|
| Rapamycin in mice | [Harrison et al., Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC2786175/) gives pooled control and treated ages at 90% mortality. For females, 100 × (1245 − 1094) / 1094 rounds to 14%. For males, 100 × (1179 − 1078) / 1078 rounds to 9%. | An average lifespan change or a human effect |
| DrugAge rapamycin | The frozen Build 5 table includes 37 records across three species. In flies, 38.4 − 4.29 = 34.11 percentage points. The mouse minimum is zero. | A pooled effect or uniformly positive change |
| DrugAge metformin | The 54 records span six species. In flies, 17.24 − (−66) = 83.24 percentage points. Both singleton groups have a width of zero. | How frequently results were positive |
| PREDIMED | [Revised analysis](https://doi.org/10.1056/NEJMoa1800389) and [withdrawal notice](https://pubmed.ncbi.nlm.nih.gov/29897867/). The three groups account for 96 + 83 + 109 = 288 primary events. | Adjusted hazard ratios from these counts alone |
| US POINTER | The [abstract](https://pubmed.ncbi.nlm.nih.gov/40720610/) reports a contrast of 0.029 standard deviations per year. Subtracting the displayed rounded group slopes gives 0.030. Keep the reported contrast. | Long-term dementia prevention |
| What does HbA1c measure? | Follow the NLM source and inspect the limitation. | A personal diagnosis |

These are curated examples. Accessible and technical answers share a version, study locator and limitations. Technical mode shows calculations where supported. The public build derives ranges from a frozen aggregate table. Source-level verification requires the separate authorised snapshot.

## Bulk input checks

The [register](sources.json) gives the expected versions, counts, attribution and pending checks. The counts refer to source records, including lexical atoms. The raw datasets and local review queues are excluded from Git. Obtain the matching inputs independently where permitted. A rolling download can change. Never edit an expected digest just to make an input pass.

The operator can run all checks in one process. Supply four local paths and omit `--save-in` for an entirely read-only run.

```sh
python3 -B -m tools.gate --corpus "$CORPUS" --report "$REPORT" --clinical "$CLINICAL" --upstream "$UPSTREAM"
```

| Variable | Input | Validation |
|---|---|---|
| CORPUS | Frozen public-only JSONL of the seven HAGR builds | Pinned bytes, unique IDs, version and row totals, exact decimal extrema and all endpoint associations |
| REPORT | Specific digest-named Europe PMC review JSON beside its receipts and JATS files | 176 PMID–DOI pairs, 29 XML digests, body paragraph locators, publication links and rights signals |
| CLINICAL | Audited read-only reference SQLite snapshot | Exact database fingerprint, nine counts, 413 source assets and record-to-asset links |
| UPSTREAM | Local root containing the pinned MedlinePlus topic ZIP, genetics XML and Mondo OBO paths listed in the register | Rebuild a directory of 1,017 topics, 2,840 genetics records and 36,102 terms. This subset already contributes to the clinical total. |

The upstream rebuild is independent of the SQLite snapshot. It reads IDs, labels and review status without copying article bodies. [NLM topics](https://medlineplus.gov/xml.html), [NLM genetics](https://medlineplus.gov/download/ghr-summaries.xml) and [Mondo](https://mondo.monarchinitiative.org/pages/download/) provide the source formats. Separate commands `python3 -B -m tools.reference "$UPSTREAM"` and `python3 -B -m tools.batch "$REPORT"` support partial reviews. Missing inputs leave the combined check incomplete.

Optional `--save-in` takes an existing private directory outside any checkout. Each successful literature or reference stage writes its own digest-named review JSON with owner-only permissions. Earlier successful stages survive a later failure. Keep or discard each output separately. The public runtime has no loader for either file. Do not commit the outputs.

## Endpoint identities

Where available, run `python3 -B -m tools.frozen "$MANIFEST" "$CORPUS"` with the original scientific input manifest and matching snapshot. The tool checks the canonical manifest hash, question suite identity and corpus hash. The optional `--show-ids` flag prints local record IDs for a private audit. Ordinary output omits them.

The ID commitment covers sorted lists of compound, species, minimum ID and maximum ID from the frozen validation table, encoded with Python's default JSON separators. Nine species groups give 18 positions and 16 distinct IDs because two groups are singletons. A swapped ID fails even if every number is unchanged. Ties are retained by the generic aggregator. These two frozen cases require a single ID at each endpoint. Interior values are protected by snapshot identity but are not individually re-adjudicated against the original studies.

A generic Build 5 source with different row identifiers can use the [numeric comparison](METHODS.md). The exact snapshot and the local index IDs cannot be recovered from the aggregate table. A reproduction against the latest HAGR download needs its own version, identifiers and evidence review.

## Reconciliation and approval

The receipt set covers 173 timeline articles and three methods papers. There are 28 further bibliography items outside this set. They require separate source and edition checks. The original 13 overlapping references split into six without links, five with comments only, CALERIE with an [affiliation correction](https://doi.org/10.1038/s43587-023-00432-y) and PREDIMED with two republication links plus three comments. The ten original keyword flags omit the republication links. The review queue preserves direction and distinguishes integrity notices, changes of version, comments and unknown types.

Review all source passages, tables, notices and rights before admitting claims. A matched DOI, a printed licence label, an isolated test or an absence of notices cannot approve a claim. Proposed significance stays blank. Promotion is a separate reviewed source change with a new pinned edition. Keep previous versions available for rollback.

## Optional second literature batch

The 42 summaries include 29 PubMed references. Thirteen are in the first batch. Run `python3 -B -m tools.acquire "$PRIVATE_OUTPUT"` only when the 16 additional citations need a fresh check. The command sends the fixed public PMIDs in one request to [Europe PMC](https://europepmc.org/RestfulWebService). It accepts no chat text, user identifiers or custom URLs. It makes no further requests and does not follow redirects. The local receipt retains identifiers, a response digest, retrieval time, notice relationships and licence signals. Abstracts and full texts stay out of the receipt. If a result is missing or disagrees with the pinned DOI, the screening step returns an incomplete status. Keep the previous batch unchanged.

## Screening a Europe PMC abstract batch

Run this operator workflow outside the live agent. Keep a single digest-named Europe PMC core JSON response named `aging-<sha256>.json` alongside one `literature-v1` and one `citations-v2` receipt in a private directory outside Git. The first cohort search used MED records with abstracts and open access, limited to titles containing healthspan, healthy ageing, healthy aging or frailty. A first results page is a discovery sample. No systematic review or coverage claim follows.

```sh
python3 -B -m tools.literature "$PRIVATE_OUTPUT" --fetch
```

Without the flag the run stays offline. With it, the tool sends only numeric PMC identifiers to the fixed Europe PMC fullTextXML endpoint, spaces requests by at least a second and stops new requests on service pauses. Existing successful receipts can be reused. Preserve the cache. Resume with the same command when the service permits. Changed files, ambiguous input sets and incomplete checks need investigation. No preprint is promoted. A link to a preprint on an otherwise eligible journal record is tracked separately. Possible duplicate DOIs or PMC identifiers, unresolved changes, retractions and unrecognised relationships are held for review.

The private search index covers the input abstracts, including held records for screening. It also indexes body paragraphs from XML passing PMID, DOI, available PMC identity and matching CC BY or CC0 link checks. A publisher label is a screening signal. Inspect the source, applicable rights, third-party exclusions, corrections, endpoint and context before reuse. Operator outputs have ingestion and distribution disabled. Index tokens can reveal source content. Keep the files private.

For an offline phrase count, use `python3 -B -m tools.literature "$PRIVATE_OUTPUT" --count frailty`. Abstracts and article bodies can refer to the same paper. Do not add the two counts together. No text, personal information or operator files are sent to a model. This review tool does not update the public answer catalogue.

## Foundation questions

Run `python3 -B -m tools.foundations "$PRIVATE_OUTPUT"` offline. The two required inputs are the digest-named literature-v1 and citations-v2 review receipts. Add `--save` for a private, content-addressed worklist. The receipt match checks PMID and DOI, including duplicate DOIs. It does not inspect the article files, the separate discovery sample or remote services. Check other holdings before acquiring an unmatched source. An XML label reflects the earlier receipt. Verify the underlying version, rights, evidence and any comments or linked notices before use.

Choose papers by the questions they resolve. The starting references in tools/foundations.py include competing definitions of frailty, critiques of frameworks and examples of different endpoints. Extend each question with relevant replications, contrary findings, null results and systematic syntheses. Track shared cohorts and trial reports separately from distinct populations. Record the query, inclusion reasons, exclusions and search date. A framework or historical source can clarify terminology without establishing effectiveness.

Before proposing an answer for shared use, record a versioned passage or table location and the design, population, comparator, time, endpoint, units, estimate, uncertainty, limitations and any reproducible calculations. Mark unreported fields explicitly. Test unsupported inferences, such as translating a mouse lifespan result into a human benefit. Keep external search leads and personal observations separate from approved evidence.

The optional XML downloader now pauses new requests on HTTP 5xx, service restrictions, transport failures and I/O failures. The first failing response is classified without logging paths, body text or request headers. The run can still inspect cached files offline. Investigate the cause before resuming. A completed index may have unresolved requests.

## Targeted acquisition and recovery

The additional questions concern deficit accumulation, physical testing, clinical frailty scales, comparison of frailty definitions, mobility disability in a trial, a mortality-linked cohort and follow-up mTOR trials. The eight public PMID and DOI pairs in tools/harvest.py are proposed leads. They include the frailty index methods paper in the foundation worklist. Distinct publications may share a study population.

The optional input is one digest-named anchors-<sha256>.json Europe PMC core response alongside the existing review files. The harvester checks each returned pair against the fixed list, rejects repeated identifiers and reports missing records. Keep the original response outside Git. Without this file the existing discovery batch can still be processed. Two private indexes separate the supplement from the discovery batch. The original literature-v1 and citations-v2 files are read only. The foundations worklist intentionally checks those two earlier receipts only.

Use `python3 -B -m tools.harvest "$PRIVATE_OUTPUT" --fetch` for the new records and the unfinished discovery results. Omit the flag to index cached files offline. The [PMC OAI-PMH API](https://pmc.ncbi.nlm.nih.gov/tools/oai/) accepts public PMC identifiers and provides full text only when permitted. This tool sends no questions, filenames or personal data. It makes serial requests, spaces them by at least one second and limits daytime use to 100 calls during weekday peak hours. Schedule the full run outside 05:00–21:00 US Eastern on weekdays. Respect any service pause. Do not loop the command. Cached successes remain available on a later run. Unavailable and held records can be checked again on a subsequent online run.

For PMC the tool saves the decompressed OAI envelope, a derived XML article with the default article namespace removed for indexing, and hashes for both. It rechecks the original envelope, normalized article, identifiers and licence links before reuse. A saved source or search hit always requires scientific and reuse review. Review tables and figures directly because the paragraph index deliberately skips them.

## Six-batch private registry

Use `python3 -B -m tools.registry "$PRIVATE_OUTPUT"` to join literature-v1, citations-v2, aging, anchors, social and sleep. Only exact digest filenames qualify. The older foundations command intentionally retains its original two-receipt scope. Run after the downloader finishes for a final count. During a download the snapshot can lag. Source XML in the earliest receipt is counted as previously reported. Later eligible cached XML is rechecked offline. Existing holds in separate screening reports remain in force. Eligible means uncached under the metadata rules, including possible earlier failed requests.

Optionally append `--add movement 2795824 33028588` to request up to 60 fixed public PMIDs in one Europe PMC metadata query. Use a fresh short lowercase alphanumeric label for each new batch. Supply only public literature IDs. Known IDs are skipped. The operator keeps complete responses outside Git and refuses partial or mismatched ID sets. The registry records batch digests, routes and identifiers. It neither fetches full texts nor authorises claims. Distinct IDs may share study participants.

## Offline claim review and release boundary

Run `python3 -IB -m unittest discover -s .` or the existing test command. Use
`python3 -B claim_review.py` for a candidate graph interchange example.
Five manually mapped observations refer to two publications in the pinned atlas.
The dependency groups are conservative labels, not a proof of independence.
The context filter is deliberately narrow. Comparator, timing, dose and
analysis details would need review before synthesis. Opposing directions
trigger inspection, and a nonsignificant result remains inconclusive.
The two human lifespan questions are deliberately unsupported in this sample.

ReportedOutcome is an internal data tuple, not a registered MeTTa predicate.
The example never evaluates article content or executes graph expressions.
Truth values remain null until a calibrated, reviewed mapping exists.
No actual PLN backend or live channel is connected. Source findings,
review labels and model-derived hypotheses must remain distinct.

From the candidate root run `python3 -IB tools/release_check.py TREE`
with a separately verified SHA-1 Git tree ID. Check the ID independently
before running new code. The check covers the staged candidate, including
nested use at open-source/, and rejects unpinned trees, changed tracked
files, visible untracked files, symlinks and submodules. Ignored files,
Git history, sensitive content and credentials need separate review.
Never publish the private branch or package the working directory.
No export, GitHub operation or permission change occurs.

## Publication revision audit

The offline registry now writes schema 2 checkpoints. Keep the earlier snapshots.
The audit records directed PMID links, unresolved references and review flags.
A reciprocal link is one relationship seen from both records. Multiple errata
can belong to a single study. Review the correction text and affected methods,
tables and conclusions separately. A correction can concern an affiliation.
The fixed [retraction notice](https://pubmed.ncbi.nlm.nih.gov/42688844/) marks
its original as excluded even in a later batch without the notice.

Acquisition status is independent of claim review. A notice can have cached XML
and still be excluded. The audit marks review dependencies for directly keyed
PMID summaries, five example claims and their two groups. These flags apply to
the private registry only. They do not suppress existing research demo output,
recompute scientific estimates or alter PLN truth values. There is no automatic
clearance. Review unknown links, commentary and preprint overlap separately.
No source text or external executable content enters the dependency graph.

## Optional interdisciplinary catalogue

Run `python3 -B -m tools.disciplines "$PRIVATE_OUTPUT" --fetch` once from the research root.
Omit the flag for offline verification. One fixed arXiv Atom request and up to eight
Crossref works queries use public IDs only. The fixed reading list is exploratory.
The three historical DOI leads are timeline rows 001, 004 and 008. Keep the
original bibliography unchanged. Check editions and source identity manually.

Only complete identifier-matched responses are stored. Abstracts and titles are
untrusted third-party content. Full text is never fetched by this command.
Keep all receipts outside Git. A failure can stop one provider while leaving the
other available. Exit status 2 indicates partial coverage. Respect service delays
and never schedule tight retry loops. Existing successes are verified on reuse.
The separate catalogue flags exact DOI overlaps where present. A missing DOI
or lack of a match cannot establish independence. No graph insertion, learning,
publication, programme execution from source text or inference is authorised.

## Offline interdisciplinary discovery

From the research root, run
`python3 -B -m tools.catalogue "$PRIVATE_OUTPUT" "$ORIGINAL_REVIEW_DIRECTORY"`.
The second argument is the directory with the first Europe PMC review JSON and
its XML files. Both inputs stay local. Do not use a path supplied by a model.
The builder uses the original report pinned in the literature-v1 receipt,
rechecks legacy paragraph hashes and ordinals, and reads other articles by
source batch digest. It ignores SQLite history. No old indexes are deleted.

The private discovery checkpoint contains one entry per PMID, a separate
arXiv/Crossref catalogue, and a directory of versioned dataset references.
Dataset counts are register metadata, not person-level data or graph edges.
The checkpoint preserves the revision audit. Payloads remain blocked for
inference, distribution and ingestion. No abstract or paragraph text is copied
into the new thematic index. The original local text can be resolved by batch,
public ID and location. A body ordinal is one-based and includes skipped blocks
in the count, matching tools.index_literature. Digests bind the normalized
paragraphs, not the typography. Abstract and title digests use the original
decoded strings. The legacy XML must match both its file and locator hashes.

Study tags are publication-type labels and can overlap. They are not quality
scores. Mention categories use a small English dictionary. For example, memory
can concern a computer, survival can concern cells, and the gene label only
covers a few terms. No entity disambiguation or effect extraction is implied.
Activity leads require both categories in the same abstract or body paragraph.
Titles, external records, flagged revisions, duplicate holds and publication
holds are excluded from that shortlist. Identifier or rights review may still
be pending. Check the study population, comparator, endpoint, causal design,
overlap and source terms before use. The first five PMIDs are examples in
lexicographic order. No ranking or approval is implied.

### Human flourishing

Run the catalogue as above to create discovery schema 2. Keep earlier snapshots separate.
The flourishing section links PubMed abstract or paragraph mentions to hashes. A zero
means no qualifying phrase pair in accessible sections. Negation, controls, polysemy
and background references can produce hits. Check source, study design, actual outcome,
direction, alternatives, overlapping cohorts and revisions before drawing conclusions.
Personal accounts can motivate questions. Survivor anecdotes cannot establish safe doses.
No confidence is assigned. External metadata stays separate.

Run `python3 -B -m tools.flourishing` for two synthetic proposals and a preference
example. Thresholds are illustrative, not a validated scale. No assignment, personal
data storage, execution or shared memory write occurs. For conceptual background
see VanderWeele (2017), PMID 28705870. The terms here are independent search cues.

Use registry --recover LABEL PMID ... to permit partial metadata retrieval (up to
60 public IDs). Repeat the original list to request only outstanding IDs.
A partial result needs a matching hitCount and unique requested MED identifiers.
Private pending receipts record historical omissions even after recovery. Check
current registry membership before retry. No automatic retries. --add stays strict.
Expanded discovery cues include placebo interventions and hypertension. A placebo
comparator does not establish measured expectations. Hypertension can be a diagnosis
rather than a measured pressure. Compare snapshots using the same code revision.

### Bounded literature campaigns

Run python3 -B -m tools.campaign PRIVATE_FOLDER --discover for six fixed public
Europe PMC searches. Snapshots freeze the first 60 IDs per topic in service order.
This is exploratory sampling with ranking and vocabulary bias. It cannot establish
coverage, evidence strength or absence of research. The page size is a transfer
budget. Review the counts before using --fetch separately to obtain core metadata.
No private search terms, full texts, inference or publication. Reuse the same
folder for offline counts (no flag) or resume with the appropriate flag. Use one
writer at a time. An interrupted request may need repeating. Cached IDs and known
retractions are skipped. Missing IDs remain queued. Respect service pauses.

### Sentence appraisal (discovery schema 3)

Run the existing offline catalogue command. The private appraisal field narrows
activity and flourishing leads to cues in one sentence. Locate via PMID, section,
one-based BREAK split position and UTF-8 SHA-256 digests. Abbreviations and markup
can split or join sentences incorrectly. The queues overlap at publication level.
Checks label language only. Verify population, comparator, timing, actual endpoint,
effect units, interval, direction, adjustments and conflicting findings in context.
A null phrase is not equivalence. Shared NCT mentions can be citations. Verify
cohort overlap manually even when no ID matches. Recheck revisions before use.
No automatic promotion to claims, graph weights or shared answers.

For a separate six-query metadata campaign add --extended to both the --discover
and --fetch calls. The topics are blockchain, quantum applications, medical
history, causal methods, equity and reproducibility. These searches cover the
biomedical index only. Coverage counts are lexical PMID matches, including held
records. Compare runs with the same code revision. A shared trial identifier
links reports for review only. Connected groups do not quantify independent
samples. The challenge uses a curated case and fictional dependency graph.

## Investigate two topics offline

Run `python3 -B -m tools.paths --ask` and type a question about two topics, such
as purpose and mitochondrial health. Use `--help` for accepted topic names.
The parser uses a fixed vocabulary and mention order. It does not interpret
negation, personal circumstances, direction or causality. Use public research
questions only. The program does not store the question. The terminal may
retain input. No external model, network request or executable query is used.

Run `python3 -B -m tools.paths --withhold 25104777` for a counterexample. Eight
manually selected abstract paraphrases supply the public graph. Sentence numbers
and abbreviated SHA-256 hashes refer to these notes in public mode. PubMed links
allow manual checking. In the teaching example the apparent fallback through
postoperative walking is blocked by a curated role check. Other paths may also
have incompatible roles. The tool cannot identify all such cases.

For a local operator catalogue use `python3 -B -m tools.paths meaning mitochondria
--local CACHE ORIGINAL` with the same two directories as tools.catalogue. This
rebuilds the usual private receipts. Only eligible PubMed records for discovery
enter this graph. Titles do not create links. Flagged records and notice types
are excluded. Identifier and rights review permit metadata discovery only.
A displayed locator identifies the first matching sentence in one example PMID.
The full underlying passages remain local.

Search enumerates simple undirected paths up to three links. Each link requires
both tags in one sentence. Sort by fewest links, then largest minimum distinct
PMID count per link, then alphabetically. Inspect the first indirect path if
available. This ranking can favour common terms. Shared PMIDs or trial mentions
are overlap warnings. Zero matches never establish independence. Question
templates generate research leads and alternative explanations for selected
domains. No hypothesis is admitted as a claim.

For two links A-B-C, run the Python PLN strength audit over a uniform draw from
the included publications with readable non-title sections. Events mean that a
tag occurs somewhere in a publication. They can occur in different sentences.
Compare the conditional independence estimate with the observed fraction of
A-tagged publications also mentioning C. The selected collection is biased.
Neither number estimates a biological effect or a probability for a person.
Native Omega revision remains a separate synthetic verification.

## Supplements, biohacking and emerging therapies

Run `python3 -IB research.py "Does shilajit affect hallmarks of ageing?"` offline.
The 22 original drafts in interventions.json cite public sources. The digest checks file
integrity only. Lookup uses fixed keywords and static notes without live notice checks.
Class queries return selected examples. Multiple matches do not establish combination
effects, clinical suitability, safety or an effect on lifespan.

With existing private receipts, run
`python3 -B -m tools.interventions ~/elara-rc2-review ~/elara-review/knowledge-packs/literature-review-v1`.
Append `--fetch` to request missing anchor metadata from Europe PMC. The request
contains public identifiers only. No full texts are requested. Rerun offline to audit.
Each PMID counts once per group. Total includes title hits and excluded records.
Abstract and body columns can overlap and omit excluded records. Extra search terms
expand discovery only. Counts do not rate quality, establish efficacy or clear rights.

## Unprompted topic selection

Run `python3 -B -m tools.discover` on eight selected teaching notes. For the
existing private PMID catalogue, run
`python3 -B -m tools.discover --local ~/elara-rc2-review ~/elara-review/knowledge-packs/literature-review-v1`.
The second command refreshes the private catalogue checkpoint offline. Either mode
accepts `--withhold PMID` to simulate omitting one source from the scan.

The scan enumerates cross-family endpoint pairs over a fixed health vocabulary.
It skips pairs with direct same-sentence hits in readable abstracts or body text.
It searches seven possible connecting topics, rejects shared PMIDs or detected
trial IDs between links, and applies the path role checks. Each link needs a
remaining mention, comparison or measurement cue outside tagged syntheses and
context. Papers with detected uncertainty on that link cannot supply it.
A mention can still be irrelevant or negative. Missing identifiers can hide overlap.
The ordering favours more distinct PMIDs on the thinner link, then more in total,
then alphabetical path order. Up to three distinct endpoint pairs are displayed.
The template asks about an association and adjustment. Review variable definitions,
populations, timing and potential collider bias before considering adjustment.
This is a reading queue. It cannot establish novelty, mediation or clinical benefit.
