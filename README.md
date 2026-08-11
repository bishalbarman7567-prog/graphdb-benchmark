# Graph Database Cloud Benchmark

A reproducible benchmark comparing [CognoDB Cloud](https://console.cognodb.com)
against four other graph databases on identical hardware limits, an identical
public dataset, and identical query workloads.

> **Status: harness complete, numbers not yet run.** This repository contains
> a fully automated benchmark suite. The results tables and charts below are
> populated by `generate_report.py` after you run each platform locally with
> your own free-tier accounts (see "Reproducing this benchmark"). Filling
> in the results is the last step before submission — see the checklist at
> the bottom of this README.

## Platforms compared

| Platform | Why chosen | How it's run here |
|---|---|---|
| **CognoDB Cloud** | The platform under evaluation. | Free `c0` cloud instance. |
| **Neo4j AuraDB Free** | Cypher's reference implementation; the obvious baseline since CognoDB targets Bolt/Cypher compatibility. | Free cloud tier. |
| **Memgraph** | In-memory graph DB, Cypher-compatible, popular for latency-sensitive workloads — a useful contrast to disk-backed platforms. | Self-hosted via Docker, resource-capped (see below). |
| **ArangoDB** | Multi-model (not graph-only), AQL instead of Cypher — tests whether the comparison holds up across query languages, not just Cypher dialects. | Self-hosted via Docker, resource-capped. |
| **FalkorDB** | Redis-module graph database (formerly RedisGraph lineage), sparse-matrix-based traversal engine — architecturally the most different of the five, a good stress test of "does the underlying engine matter more than the API." | Self-hosted via Docker, resource-capped. |

Two are managed free tiers (CognoDB, Aura); three are self-hosted and
resource-capped in `docker-compose.yml` to match. This mixes "true free
managed tier" with "capped self-hosted" rather than five managed free tiers,
because most graph databases don't offer one — see **Fairness** below for
why that's still a like-for-like comparison and where it isn't.

## Fairness

All five platforms are limited to the same resource envelope as CognoDB's
free tier: **0.5 vCPU, 256 MB RAM, 1 GB disk.**

- CognoDB and Neo4j AuraDB Free: these are the providers' own free-tier
  limits, not independently verifiable beyond their published specs (recorded
  in `run_benchmark.py::PLATFORM_SPECS` and reproduced in the results table).
- Memgraph, ArangoDB, FalkorDB: capped explicitly in `docker-compose.yml`
  via Docker's `deploy.resources.limits` (0.5 CPU, 256M memory).

**Known fairness gaps to disclose, not hide:**
- Managed free tiers may apply throttling, connection limits, or noisy-neighbor
  effects that a locally-capped Docker container doesn't reproduce, and vice
  versa — a capped local container has no network hop to the client, while
  the two cloud platforms do. This benchmark does not attempt to equalize
  network latency; it's recorded as a caveat, not corrected for.
- "0.5 vCPU" means different things on different underlying hardware. This
  matters most for absolute latency numbers; the aggregation and traversal
  *shape* comparisons (how each platform's latency grows with hop depth) are
  more robust to this than the raw millisecond values.
- Run all five benchmarks from the same client machine, in the same
  session, back-to-back, to hold network path and local CPU contention as
  constant as possible — record the client machine's specs and region in
  the results below.

## Dataset

**SNAP `ca-AstroPh`** — a co-authorship network from arXiv Astrophysics
(1993–2003). Source: https://snap.stanford.edu/data/ca-AstroPh.html

- **18,772 nodes** (authors), **198,110 relationships** (co-authorship edges,
  deduplicated as directed pairs) — comfortably inside the required
  100k–500k relationship range and small enough to fit the 1 GB / 256 MB
  free-tier limits on every platform.
- Fetched and parsed by `common/dataset.py`, which also draws a **fixed,
  seeded 200-node sample** (`data/query_nodes.json`, seed=42) used for every
  traversal/lookup benchmark on every platform, so all five see identical
  query inputs.
- Load method: identical on every platform — batched `UNWIND`/bulk-insert of
  2,000 rows per batch through each platform's official driver (see
  "Methodology → Load method" below for why driver batching was chosen over
  each platform's native bulk-import tool).

## Data model

Single label/type on every platform: `(:Author {id})-[:COAUTHOR]->(:Author)`.
`Author.id` is indexed on every platform before the lookup/aggregation
benchmarks run (index creation itself is not included in the ingest timing).

## Required metrics — where each is implemented

| Category | Metric | Implementation |
|---|---|---|
| Data loading | Ingest throughput | `common/harness.py::run_ingest` — wall-clock timed node then edge load, nodes/sec and rel/sec |
| Traversals | 1/2/3-hop latency | `common/harness.py::run_timed_workload` against `adapter.one_hop/two_hop/three_hop` |
| Lookups | Point + indexed lookup | `adapter.point_lookup` / `adapter.indexed_lookup` |
| Aggregations | Count over relationship type | `adapter.aggregation` |
| Mixed workload | Concurrent read/write throughput | `common/harness.py::run_mixed_workload`, 80/20 read/write mix, `ThreadPoolExecutor`, sweep at 1/10/40 clients |
| Footprint | Resource usage where observable | `adapter.footprint()` — honestly returns `"not observable"` on platforms that don't expose it via the driver |

Every read workload: **20 warm-up iterations (discarded)**, then **100
measured iterations** cycling through the fixed 200-node query sample,
reporting p50/p95 (see `common/metrics.py::percentile`). Aggregation is
capped at 30 iterations since a full-graph count is the most expensive
single query and doesn't need 100 runs to stabilize.

## Methodology

- **Same dataset, same queries, same client, same region for every platform** —
  run all five from one machine in one sitting; record that machine's specs
  in the results.
- **Load method**: driver-batched `UNWIND` inserts (batch size 2,000) rather
  than each platform's native bulk-import tool (e.g. `neo4j-admin import`,
  `arangoimport`). This is deliberately the *less* favorable path for every
  platform equally — native bulk tools are typically 5-10x faster than
  driver inserts but aren't uniformly available or comparable across all
  five platforms (CognoDB Cloud has no filesystem access for a bulk loader,
  for instance), so driver batching is the common denominator that's fair
  to compare. **This is a real limitation of the ingest numbers** — they
  measure "driver insert throughput," not "best-case load throughput" — and
  is called out again in Caveats.
- **Warm-up before every timed workload**, cold-start numbers not separately
  measured in this version (see "What's not done yet" below).
- **Everything is scripted**: `run_benchmark.py <platform>` is the only
  command needed per platform; `generate_report.py` builds every results
  table and chart from the raw JSON. No manual steps or hand-copied numbers.

## Results

_Run `python run_benchmark.py <platform>` for each of the five platforms,
then `python generate_report.py`, then paste the contents of
`results/RESULTS.md` here, and add the charts from `results/charts/`._

<!-- RESULTS_TABLES_GO_HERE -->

## Analysis

_Fill in after running: what do the numbers show, and where you can, why —
e.g. does an in-memory platform (Memgraph) win traversals but lose on
footprint; does driver-insert throughput correlate with query latency; does
FalkorDB's different execution engine show up as a difference in how
latency grows with hop depth rather than just a constant offset._

## Reproducing this benchmark

### 1. Provision the two managed platforms

- **CognoDB**: sign up at [console.cognodb.com/signup](https://console.cognodb.com/signup),
  create a free `c0` instance, save the `bolt+s://` URI and password.
- **Neo4j AuraDB**: sign up at [console.neo4j.io](https://console.neo4j.io),
  create a free instance, save the `neo4j+s://` URI and password.

Put both sets of credentials in `.env` (copy from `.env.example`).

### 2. Start the self-hosted platforms

```bash
docker compose up -d
```

This starts Memgraph, ArangoDB, and FalkorDB, each capped to 0.5 vCPU / 256 MB
RAM to match CognoDB's free tier.

### 3. Install dependencies and prepare the dataset

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python -m common.dataset   # downloads and prepares ca-AstroPh, seeds query_nodes.json
```

### 4. Run each benchmark

```bash
python run_benchmark.py cognodb
python run_benchmark.py aura
python run_benchmark.py memgraph
python run_benchmark.py arangodb
python run_benchmark.py falkordb
```

Each writes `results/<platform>.json`. Runs are independent and can be
re-run individually — each starts by clearing that platform's data.

### 5. Generate the report

```bash
python generate_report.py
```

Produces `results/RESULTS.md` (paste into this README's Results section)
and `results/charts/*.png`.

## What's not done yet (honest gaps in this version)

- **Cold-start numbers** are not separately measured — every reported
  latency is post-warm-up. A cold-start pass (single query immediately
  after `connect()`, before any warm-up) would need to be added to
  `harness.py` and reported alongside the warm numbers.
- **Repeated-run variance**: this harness runs each platform once per
  invocation; running `run_benchmark.py` 3+ times per platform and reporting
  variance across runs (not just within a single run's p50/p95) would
  strengthen the "engineering rigor" case and is a straightforward extension
  of the existing JSON output.
- **Native bulk-import comparison**: reporting driver-insert throughput
  alongside each platform's native bulk-loader throughput (where one exists)
  would separate "API overhead" from "storage engine ingest speed" — not
  done here; see the Methodology note on load method above.

## Project structure

```
graphdb-benchmark/
├── common/
│   ├── adapter_base.py   Abstract interface every platform adapter implements
│   ├── dataset.py         Downloads/prepares ca-AstroPh, seeds the fixed query sample
│   ├── harness.py          Platform-agnostic workload runner (ingest/traversals/lookups/mixed)
│   └── metrics.py          Percentile calculation and results serialization
├── adapters/
│   ├── bolt_cypher_adapter.py   Shared by CognoDB, Neo4j Aura, Memgraph (all Bolt+Cypher)
│   ├── arangodb_adapter.py       AQL
│   └── falkordb_adapter.py       Cypher-over-Redis-protocol
├── run_benchmark.py        CLI: run the full workload against one platform
├── generate_report.py      Builds results/RESULTS.md + charts from results/*.json
├── docker-compose.yml       Resource-capped self-hosted platforms
├── .env.example
└── results/                 Populated by running the benchmarks
```

## Submission checklist

- [ ] Run all five platforms, commit `results/*.json`
- [ ] Run `generate_report.py`, paste `results/RESULTS.md` into this README
- [ ] Add charts from `results/charts/`
- [ ] Write the Analysis section
- [ ] Fill in client machine specs and region above
- [ ] Double-check `.env` is in `.gitignore` and no credentials are committed
- [ ] Write the public-facing explainer post (see note below)

## A note on the "communication" evaluation criterion

This role is explicitly evaluated on technical communication ("how you can
explain a deep technical subject and reach an audience"), weighted equally
with methodology. The README above covers the engineering deliverable, but
the assignment separately asks for a genuinely engaging piece that earns
real audience engagement — that's a distinct writing task from this README
and is worth treating as its own deliverable (a blog post or article) rather
than folding into this technical writeup. That piece isn't included in this
scaffold — it should be written in your own voice.
