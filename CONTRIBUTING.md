# Contributing to ELARA

## Choose a project

Use **ELARA-Longevity/elara** for longevity research questions, scientific source records, evidence interpretation, N-of-1 methods and the user experience. This is the intended GitHub project name. The current preview is under local review.

Consider **[BGI-Foundry/Omega](https://github.com/BGI-Foundry/Omega)** when a change would help other Omega agents without ELARA. Examples include a general retrieval interface or a regression test for a transport bug. Start with a minimal public reproduction. Keep domain content and deployment settings out of the proposed change. Follow [Omega's contribution guide](https://github.com/BGI-Foundry/Omega/blob/main/CONTRIBUTING.md), including its tests and pull request disclosure requirements. Its maintainers decide whether to accept a contribution.

## Review evidence

1. Give the publication identifier, edition or version and exact location supporting the finding. Check for corrections, retractions and later versions.
2. Verify the population, comparison, outcome, direction, units, uncertainty and follow-up. Make derived calculations reproducible. Keep measured biomarkers distinct from clinical outcomes.
3. For N-of-1 examples, describe the periods, comparator, missing observations, measurement quality and possible carryover. Preserve each individual's result and state why any aggregation is appropriate.
4. Use original summaries and public source links. Check reuse terms before including data or extracts. Identify material requiring separate permission. Keep unreviewed source files outside the repository.

## Check a change

Use a focused branch and a conventional commit such as `test(evidence): check DOI lookup`. Add a test for the behaviour and run the suite from the repository root.

```sh
python3 -B -m unittest -v
python3 -B elara.py --demo
git diff --cached --check
```

Review every staged path and its contents. Use synthetic examples for personal scenarios. Never submit chat logs, health records, tokens, deployment configuration or private planning files. Describe the evidence, limitations, tests and relevant generated-code assistance in the review request.
