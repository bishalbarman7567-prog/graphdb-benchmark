"""
Run the complete benchmark workload against a single platform.

Usage:
    python run_benchmark.py cognodb
    python run_benchmark.py aura
    python run_benchmark.py memgraph
    python run_benchmark.py arangodb
    python run_benchmark.py falkordb

Each run reads that platform's credentials from environment variables (see
.env.example), runs the full workload via common/harness.py, and writes
results/<platform>.json. Run all five, then `python generate_report.py`
to build the README results tables.
"""
import os
import sys

from dotenv import load_dotenv

from adapters.bolt_cypher_adapter import BoltCypherAdapter
from adapters.arangodb_adapter import ArangoDBAdapter
from adapters.falkordb_adapter import FalkorDBAdapter
from common.harness import run_full_benchmark

load_dotenv()

# Advertised free/entry-tier specs, filled in from each provider's docs —
# used only for reporting fairness in the README, not for anything functional.
PLATFORM_SPECS = {
    "cognodb": {"tier": "c0 free", "vcpu": 0.5, "ram_mb": 256, "disk_gb": 1},
    "aura": {"tier": "AuraDB Free", "vcpu": "shared", "ram_mb": 256, "disk_gb": 1},
    "memgraph": {"tier": "self-hosted, capped", "vcpu": 0.5, "ram_mb": 256, "disk_gb": 1},
    "arangodb": {"tier": "self-hosted, capped", "vcpu": 0.5, "ram_mb": 256, "disk_gb": 1},
    "falkordb": {"tier": "self-hosted, capped", "vcpu": 0.5, "ram_mb": 256, "disk_gb": 1},
}


def build_adapter(platform: str):
    if platform == "cognodb":
        return BoltCypherAdapter(
            name="CognoDB",
            uri=os.environ["COGNODB_URI"],
            user=os.environ.get("COGNODB_USER", "cognodb"),
            password=os.environ["COGNODB_PASSWORD"],
        )
    if platform == "aura":
        return BoltCypherAdapter(
            name="Neo4j AuraDB Free",
            uri=os.environ["AURA_URI"],
            user=os.environ.get("AURA_USER", "neo4j"),
            password=os.environ["AURA_PASSWORD"],
        )
    if platform == "memgraph":
        return BoltCypherAdapter(
            name="Memgraph",
            uri=os.environ.get("MEMGRAPH_URI", "bolt://localhost:7687"),
            user=os.environ.get("MEMGRAPH_USER", ""),
            password=os.environ.get("MEMGRAPH_PASSWORD", ""),
        )
    if platform == "arangodb":
        return ArangoDBAdapter(
            uri=os.environ.get("ARANGO_URI", "http://localhost:8529"),
            user=os.environ.get("ARANGO_USER", "root"),
            password=os.environ.get("ARANGO_PASSWORD", ""),
            db_name=os.environ.get("ARANGO_DB", "benchmark"),
        )
    if platform == "falkordb":
        return FalkorDBAdapter(
            host=os.environ.get("FALKORDB_HOST", "localhost"),
            port=int(os.environ.get("FALKORDB_PORT", 6379)),
            password=os.environ.get("FALKORDB_PASSWORD") or None,
            graph_name=os.environ.get("FALKORDB_GRAPH", "benchmark"),
        )
    raise ValueError(f"Unknown platform '{platform}'. Choose from: {list(PLATFORM_SPECS)}")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in PLATFORM_SPECS:
        print(__doc__)
        sys.exit(1)

    platform = sys.argv[1]
    adapter = build_adapter(platform)
    specs = PLATFORM_SPECS[platform]

    caveats = []
    if platform == "arangodb":
        caveats.append(
            "ArangoDB traversal queries use AQL's ANY direction, matching the undirected "
            "COAUTHOR semantics used on the Cypher platforms; see adapters/arangodb_adapter.py."
        )

    run_full_benchmark(adapter, specs, caveats=caveats)


if __name__ == "__main__":
    main()
