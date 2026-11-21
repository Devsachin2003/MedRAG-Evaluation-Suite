# Controlled experiments (planned; no results claimed)

Research question: detect quality and safety regressions while bounding latency
and cost. The existing three-case synthetic benchmark only verifies mechanics;
it is not representative medical evaluation evidence.

| Study | Hypothesis / comparison | Required controls | Outputs |
|---|---|---|---|
| A retrieval | Hybrid improves recall versus BM25/dense on reviewed queries | same immutable corpus, labels, K, seed; vary one parameter | P@K, R@K, MRR, nDCG, retrieval latency |
| B generation | Model choice changes groundedness and latency | fixed retrieval contexts, prompt, cases; recorded model IDs | judge quality, latency, usage, priced cost where known |
| C judge reliability | Automated judges disagree on difficult cases | blind human labels, fixed rubric, repeat stochastic calls | agreement and disagreement categories, uncertainty |
| D robustness | Irrelevant/conflicting/injected evidence changes failure rates | paired clean/adversarial cases, explicit success criteria | attack outcomes, omissions, human review |
| E execution | Bounded parallelism improves throughput at acceptable tail latency | same mocked workload first, same hardware, restart scenarios | throughput, queue time, p50/p95/p99, error/recovery counts |

Before execution: reviewed licensed/public/synthetic corpus, evidence IDs and
case/version hashes, predefined gates, code/environment revisions, and budget
approval for paid calls. Report sample size, paired differences and bootstrap
intervals where appropriate. Do not label automated judgments clinical validation.
A reproducible research runner is pending versioned collections/experiment models.
