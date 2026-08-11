"""
Reads every results/<platform>.json produced by run_benchmark.py and
generates:
  - results/RESULTS.md         markdown tables, ready to paste into the README
  - results/charts/*.png       bar charts per metric category (requires matplotlib)

Usage: python generate_report.py
"""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

RESULTS_DIR = Path(__file__).resolve().parent / "results"
CHARTS_DIR = RESULTS_DIR / "charts"


def load_all_results() -> list[dict]:
    files = sorted(RESULTS_DIR.glob("*.json"))
    if not files:
        raise SystemExit("No results found. Run run_benchmark.py for each platform first.")
    return [json.loads(f.read_text()) for f in files]


def md_ingest_table(all_results: list[dict]) -> str:
    lines = [
        "| Platform | Nodes/sec | Rel/sec | Total load time (s) |",
        "|---|---|---|---|",
    ]
    for r in all_results:
        ing = r["ingest"]
        lines.append(
            f"| {r['platform']} | {ing.get('nodes_per_second', 'n/a')} | "
            f"{ing.get('relationships_per_second', 'n/a')} | {ing.get('total_load_seconds', 'n/a')} |"
        )
    return "\n".join(lines)


def md_latency_table(all_results: list[dict], section: str, subkeys: list[str]) -> str:
    header = "| Platform | " + " | ".join(f"{k} p50 (ms) | {k} p95 (ms)" for k in subkeys) + " |"
    sep = "|" + "---|" * (1 + 2 * len(subkeys))
    lines = [header, sep]
    for r in all_results:
        cells = [r["platform"]]
        for k in subkeys:
            entry = r[section].get(k, {})
            cells.append(str(entry.get("p50_ms", "n/a")))
            cells.append(str(entry.get("p95_ms", "n/a")))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def md_aggregation_table(all_results: list[dict]) -> str:
    lines = ["| Platform | p50 (ms) | p95 (ms) |", "|---|---|---|"]
    for r in all_results:
        agg = r.get("aggregation", {})
        lines.append(f"| {r['platform']} | {agg.get('p50_ms', 'n/a')} | {agg.get('p95_ms', 'n/a')} |")
    return "\n".join(lines)


def md_mixed_table(all_results: list[dict]) -> str:
    levels = sorted({int(k) for r in all_results for k in r.get("mixed_workload", {})})
    header = "| Platform | " + " | ".join(f"{lvl} clients (qps)" for lvl in levels) + " |"
    sep = "|" + "---|" * (1 + len(levels))
    lines = [header, sep]
    for r in all_results:
        cells = [r["platform"]]
        for lvl in levels:
            entry = r.get("mixed_workload", {}).get(str(lvl), {})
            cells.append(str(entry.get("queries_per_second", "n/a")))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def md_caveats(all_results: list[dict]) -> str:
    lines = []
    for r in all_results:
        if r.get("caveats"):
            lines.append(f"**{r['platform']}**")
            for c in r["caveats"]:
                lines.append(f"- {c}")
    return "\n".join(lines) if lines else "_No platform-specific caveats recorded._"


def make_chart(all_results: list[dict], section: str, subkey: str, title: str, filename: str):
    CHARTS_DIR.mkdir(parents=True, exist_ok=True)
    platforms = [r["platform"] for r in all_results]
    p50s = [r[section].get(subkey, {}).get("p50_ms", 0) for r in all_results]
    p95s = [r[section].get(subkey, {}).get("p95_ms", 0) for r in all_results]

    x = range(len(platforms))
    width = 0.35
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar([i - width / 2 for i in x], p50s, width, label="p50")
    ax.bar([i + width / 2 for i in x], p95s, width, label="p95")
    ax.set_xticks(list(x))
    ax.set_xticklabels(platforms, rotation=20, ha="right")
    ax.set_ylabel("Latency (ms)")
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(CHARTS_DIR / filename, dpi=150)
    plt.close(fig)


def main():
    all_results = load_all_results()

    sections = [
        ("## Ingest throughput", md_ingest_table(all_results)),
        ("## Traversal latency (1/2/3-hop)", md_latency_table(all_results, "traversals", ["1hop", "2hop", "3hop"])),
        ("## Lookup latency", md_latency_table(all_results, "lookups", ["point", "indexed"])),
        ("## Aggregation latency", md_aggregation_table(all_results)),
        ("## Mixed read/write throughput", md_mixed_table(all_results)),
        ("## Caveats", md_caveats(all_results)),
    ]

    out = ["# Benchmark Results\n"]
    for heading, table in sections:
        out.append(f"{heading}\n\n{table}\n")

    (RESULTS_DIR / "RESULTS.md").write_text("\n".join(out))
    print(f"Wrote {RESULTS_DIR / 'RESULTS.md'}")

    for hop in ["1hop", "2hop", "3hop"]:
        make_chart(all_results, "traversals", hop, f"{hop} traversal latency", f"{hop}_latency.png")
    for kind in ["point", "indexed"]:
        make_chart(all_results, "lookups", kind, f"{kind} lookup latency", f"{kind}_lookup.png")

    print(f"Wrote charts -> {CHARTS_DIR}")


if __name__ == "__main__":
    main()
