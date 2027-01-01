# ELARA
**Evidence-Led Adaptive Rejuvenation Assistant**

*What would you like to keep doing as you grow older?*

ELARA is a specialised application of [Omega](https://github.com/BGI-Foundry/Omega) for **longevity research, personalised health optimisation and human flourishing**. She brings together scientific literature, individual observations and probabilistic reasoning to investigate what helps people live well for longer.

Conceived and developed by Jasmine K. Smith with assistance from ChatGPT and Codex · [Why ELARA exists](ORIGIN.md)

> **Research and education only.** ELARA does not provide medical advice, diagnosis or treatment. Consult a qualified healthcare professional before making decisions about your health.

## When should more evidence change your mind?

Imagine finding the same result in ten papers. Did ten independent teams reproduce it, or did one trial generate ten publications?

ELARA flags reports that mention the same trial. Her revision adapter requires a matching claim and an explicit independence check before combining evidence.

Try it offline with Python 3.10+ and SQLite FTS5. No account or API key required.

```sh
python3 -B -m tools.replication
```

In this synthetic example, 100 citations carry no extra evidential weight. An independent replication raises confidence from 0.90 to 0.947. These are **Probabilistic Logic Networks (PLN)** values, not clinical probabilities. We verified the result against [Omega’s native revision rule](METHODS.md) in an isolated container.

## What ELARA adds to Omega

- **Scientific discovery.** Search across disciplines, screen abstracts and full texts, and trace a promising connection to the sentence where it appeared.
- **Evidence review.** Check identifiers and reuse permissions, flag corrections and retractions, and trace which claims depend on a challenged source.
- **Inspectable reasoning.** Recalculate published figures, examine assumptions and see which conclusions survive when a premise changes.
- **Personalised investigation.** Explore self-directed N-of-1 study designs, compare individual responses and weigh changes against enjoyment, effort and personal priorities.

## Two investigations

1. **Does physical activity preserve both mobility and cognition?** Compare two reports from the same LIFE trial.
   `python3 -B -m tools.investigate life`
2. **Could a sense of purpose influence healthy longevity independently of conventional biological risk factors?** Explore how baseline health changes the interpretation of a mortality association.
   `python3 -B -m tools.investigate purpose`

Both use curated abstracts. Try adding `--withhold 42166433` to the second command to simulate a source hold and see which conclusion is suspended.

## Four more questions

| Question | Run |
|---|---|
| Does walking help people live to 100? | `python3 -B -m tools.challenge` |
| What happens when a scientific premise is withdrawn? | `python3 -B -m tools.pln` |
| Can a group average conceal opposite individual outcomes? | `python3 -IB n_of_one.py` |
| How many hallmarks of ageing are there? | `python3 -IB research.py "How many hallmarks of aging are there?"` |

## Inside the research preview

**What would ELARA investigate next?** Run `python3 -B -m tools.discover` without supplying topics. ELARA scans the eight summaries in the example evidence collection, chooses a pair and a connecting topic, and drafts a question for review. Try `--withhold 25104777` to see whether any candidate survives. The same discovery engine can operate across larger, independently acquired literature collections.

**Can a supplement change a hallmark of ageing?** Try `python3 -IB research.py "Does shilajit affect hallmarks of ageing?"`. Explore 22 draft summaries on supplements, biohacking and emerging therapies. Each identifies what researchers measured and where the evidence ends.

The standalone lookup includes **65 draft summaries across nine topic groups**. The development [research pipeline](REPRODUCE.md) registered **1,259 distinct PubMed records**. An earlier run screened **408 full texts**. The public checkout excludes raw collections, personal conversations and private memory.

On Windows, use `python` in place of `python3`. Private literature acquisition and storage depend on Unix permissions. Use Linux or WSL on a Linux filesystem for those workflows.

Run `python3 -IB research.py --demo` for the guided tour or `python3 -B -m unittest -q` to run the test suite.

## Where we’re going

We’re building towards a shared research resource that helps people investigate new questions while keeping personal context private. A planned testnet will explore RJV access to a personal research assistant, with encrypted data under the user’s control on their own device. This offline preview requires no token.

[Contribute](CONTRIBUTING.md) · [Security](SECURITY.md) · [Apache 2.0 code](LICENSE) · [CC BY 4.0 original summaries](DATA_LICENSES.md) · [Identity and branding](TRADEMARKS.md)
