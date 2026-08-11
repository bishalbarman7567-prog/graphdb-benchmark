"""
Runs the complete assignment workload (ingest, 1/2/3-hop traversals, point +
indexed lookups, aggregation, concurrent mixed read/write) against a single
adapter, using the exact same dataset and query-node sample for every
platform. This is the one place the workload logic lives — adapters only
implement the primitive operations in adapter_base.GraphAdapter.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from common import dataset
from common.metrics import PlatformResults, summarize, timed

WARMUP_ITERATIONS = 20


def run_ingest(adapter, node_ids, edges) -> dict:
    print(f"[{adapter.name}] clearing existing data...")
    adapter.clear()

    print(f"[{adapter.name}] loading {len(node_ids)} nodes...")
    start = time.perf_counter()
    adapter.load_nodes(node_ids)
    node_elapsed = time.perf_counter() - start

    print(f"[{adapter.name}] loading {len(edges)} edges...")
    start = time.perf_counter()
    adapter.load_edges(edges)
    edge_elapsed = time.perf_counter() - start

    total = node_elapsed + edge_elapsed
    result = {
        "node_count": len(node_ids),
        "edge_count": len(edges),
        "node_load_seconds": round(node_elapsed, 2),
        "edge_load_seconds": round(edge_elapsed, 2),
        "total_load_seconds": round(total, 2),
        "nodes_per_second": round(len(node_ids) / node_elapsed, 1) if node_elapsed > 0 else None,
        "relationships_per_second": round(len(edges) / edge_elapsed, 1) if edge_elapsed > 0 else None,
    }

    print(f"[{adapter.name}] creating index on Author.id...")
    adapter.create_indexes()

    return result


def run_timed_workload(fn, query_nodes, iterations) -> dict:
    # Warm-up (not counted) then the measured iterations, cycling through the
    # fixed query-node sample so every platform sees identical inputs.
    for i in range(WARMUP_ITERATIONS):
        fn(query_nodes[i % len(query_nodes)])

    latencies = []
    for i in range(iterations):
        node_id = query_nodes[i % len(query_nodes)]
        elapsed_ms, _ = timed(fn, node_id)
        latencies.append(elapsed_ms)
    return summarize(latencies)


def run_mixed_workload(adapter, query_nodes, concurrency: int, duration_seconds: int) -> dict:
    """Sustained read/write throughput at a given client concurrency (80/20 read/write mix)."""
    stop_at = time.perf_counter() + duration_seconds
    completed = {"reads": 0, "writes": 0}
    errors = {"count": 0}

    def worker(worker_id: int):
        local_reads = local_writes = local_errors = 0
        i = worker_id
        while time.perf_counter() < stop_at:
            node_id = query_nodes[i % len(query_nodes)]
            try:
                if i % 5 == 0:  # 20% writes, 80% reads
                    target = query_nodes[(i + 1) % len(query_nodes)]
                    adapter.mixed_write(node_id, target)
                    local_writes += 1
                else:
                    adapter.mixed_read(node_id)
                    local_reads += 1
            except Exception:
                local_errors += 1
            i += 1
        return local_reads, local_writes, local_errors

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker, w) for w in range(concurrency)]
        for f in as_completed(futures):
            r, w, e = f.result()
            completed["reads"] += r
            completed["writes"] += w
            errors["count"] += e
    actual_duration = time.perf_counter() - start

    total_ops = completed["reads"] + completed["writes"]
    return {
        "concurrency": concurrency,
        "duration_seconds": round(actual_duration, 1),
        "reads": completed["reads"],
        "writes": completed["writes"],
        "errors": errors["count"],
        "queries_per_second": round(total_ops / actual_duration, 1) if actual_duration > 0 else None,
    }


def run_full_benchmark(adapter, specs: dict, caveats: list[str] | None = None) -> PlatformResults:
    iterations = int(os.environ.get("BENCHMARK_ITERATIONS", 100))
    concurrency_levels = [
        int(x) for x in os.environ.get("BENCHMARK_CONCURRENCY_LEVELS", "1,10,40").split(",")
    ]
    mixed_duration = int(os.environ.get("BENCHMARK_MIXED_DURATION_SECONDS", 30))

    node_ids = list(dataset.iter_nodes())
    edges = list(dataset.iter_edges())
    query_nodes = dataset.load_query_nodes()

    results = PlatformResults(platform=adapter.name, specs=specs, caveats=caveats or [])

    adapter.connect()
    try:
        results.ingest = run_ingest(adapter, node_ids, edges)

        print(f"[{adapter.name}] running 1-hop traversal benchmark ({iterations} iterations)...")
        results.traversals["1hop"] = run_timed_workload(adapter.one_hop, query_nodes, iterations)

        print(f"[{adapter.name}] running 2-hop traversal benchmark ({iterations} iterations)...")
        results.traversals["2hop"] = run_timed_workload(adapter.two_hop, query_nodes, iterations)

        print(f"[{adapter.name}] running 3-hop traversal benchmark ({iterations} iterations)...")
        results.traversals["3hop"] = run_timed_workload(adapter.three_hop, query_nodes, iterations)

        print(f"[{adapter.name}] running point lookup benchmark ({iterations} iterations)...")
        results.lookups["point"] = run_timed_workload(adapter.point_lookup, query_nodes, iterations)

        print(f"[{adapter.name}] running indexed lookup benchmark ({iterations} iterations)...")
        results.lookups["indexed"] = run_timed_workload(adapter.indexed_lookup, query_nodes, iterations)

        print(f"[{adapter.name}] running aggregation benchmark ({iterations} iterations)...")
        agg_latencies = []
        for _ in range(min(iterations, 30)):  # aggregation over the whole graph is expensive; cap iterations
            elapsed_ms, _ = timed(adapter.aggregation)
            agg_latencies.append(elapsed_ms)
        results.aggregation = summarize(agg_latencies)

        for level in concurrency_levels:
            print(f"[{adapter.name}] running mixed workload at concurrency={level} for {mixed_duration}s...")
            results.mixed_workload[str(level)] = run_mixed_workload(
                adapter, query_nodes, level, mixed_duration
            )

        results.footprint = adapter.footprint()
    finally:
        adapter.close()

    results.save()
    return results
