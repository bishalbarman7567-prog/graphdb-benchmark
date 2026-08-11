"""
Downloads and prepares the benchmark dataset: SNAP ca-AstroPh, a collaboration
network from arXiv Astrophysics (nodes = authors, edges = co-authorship).
https://snap.stanford.edu/data/ca-AstroPh.html

18,772 nodes / 198,110 edges (undirected, deduplicated as directed pairs here)
— comfortably inside the assignment's 100k-500k relationship range and small
enough to fit every platform's free tier.

Run once:  python -m common.dataset
Produces:
  data/nodes.csv          id
  data/edges.csv           src,dst
  data/query_nodes.json    a fixed, seeded sample of node ids used for every
                            traversal / lookup benchmark on every platform,
                            so all platforms are queried with identical inputs.
"""
import csv
import gzip
import json
import random
from pathlib import Path

import requests

SOURCE_URL = "https://snap.stanford.edu/data/ca-AstroPh.txt.gz"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SEED = 42
N_QUERY_NODES = 200  # sample size used for every 1/2/3-hop + lookup benchmark


def download_raw() -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    raw_path = DATA_DIR / "ca-AstroPh.txt.gz"
    if raw_path.exists():
        print(f"Already downloaded: {raw_path}")
        return raw_path
    print(f"Downloading {SOURCE_URL} ...")
    resp = requests.get(SOURCE_URL, timeout=60)
    resp.raise_for_status()
    raw_path.write_bytes(resp.content)
    return raw_path


def parse_and_write(raw_path: Path):
    edges = set()
    nodes = set()
    with gzip.open(raw_path, "rt") as f:
        for line in f:
            if line.startswith("#"):
                continue
            src, dst = line.strip().split("\t")
            src, dst = int(src), int(dst)
            edges.add((src, dst))
            nodes.add(src)
            nodes.add(dst)

    nodes_path = DATA_DIR / "nodes.csv"
    edges_path = DATA_DIR / "edges.csv"

    with open(nodes_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id"])
        for n in sorted(nodes):
            w.writerow([n])

    with open(edges_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["src", "dst"])
        for src, dst in sorted(edges):
            w.writerow([src, dst])

    print(f"Wrote {len(nodes)} nodes -> {nodes_path}")
    print(f"Wrote {len(edges)} edges -> {edges_path}")

    # Fixed, seeded sample of node ids so every platform is benchmarked
    # against the exact same query inputs.
    rng = random.Random(SEED)
    sample = rng.sample(sorted(nodes), min(N_QUERY_NODES, len(nodes)))
    query_path = DATA_DIR / "query_nodes.json"
    query_path.write_text(json.dumps(sample, indent=2))
    print(f"Wrote {len(sample)} sampled query node ids -> {query_path}")


def load_query_nodes() -> list[int]:
    path = DATA_DIR / "query_nodes.json"
    if not path.exists():
        raise FileNotFoundError("Run `python -m common.dataset` first to prepare the dataset.")
    return json.loads(path.read_text())


def iter_nodes():
    with open(DATA_DIR / "nodes.csv") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield int(row["id"])


def iter_edges():
    with open(DATA_DIR / "edges.csv") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield int(row["src"]), int(row["dst"])


if __name__ == "__main__":
    raw = download_raw()
    parse_and_write(raw)
