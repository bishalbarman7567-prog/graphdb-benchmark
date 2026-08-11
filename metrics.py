"""Timing helpers and results serialization — shared by every platform run."""
import json
import statistics
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path

RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return float("nan")
    s = sorted(values)
    k = (len(s) - 1) * (p / 100)
    f, c = int(k), min(int(k) + 1, len(s) - 1)
    if f == c:
        return s[f]
    return s[f] + (s[c] - s[f]) * (k - f)


def summarize(latencies_ms: list[float]) -> dict:
    return {
        "n": len(latencies_ms),
        "p50_ms": round(percentile(latencies_ms, 50), 3),
        "p95_ms": round(percentile(latencies_ms, 95), 3),
        "mean_ms": round(statistics.mean(latencies_ms), 3) if latencies_ms else float("nan"),
        "min_ms": round(min(latencies_ms), 3) if latencies_ms else float("nan"),
        "max_ms": round(max(latencies_ms), 3) if latencies_ms else float("nan"),
    }


def timed(fn, *args, **kwargs) -> tuple[float, object]:
    """Runs fn once, returns (elapsed_ms, return_value)."""
    start = time.perf_counter()
    result = fn(*args, **kwargs)
    elapsed_ms = (time.perf_counter() - start) * 1000
    return elapsed_ms, result


@dataclass
class PlatformResults:
    platform: str
    specs: dict = field(default_factory=dict)
    ingest: dict = field(default_factory=dict)
    traversals: dict = field(default_factory=dict)  # {"1hop": {...}, "2hop": {...}, "3hop": {...}}
    lookups: dict = field(default_factory=dict)      # {"point": {...}, "indexed": {...}}
    aggregation: dict = field(default_factory=dict)
    mixed_workload: dict = field(default_factory=dict)  # {"10": {...qps...}, "40": {...}}
    footprint: dict = field(default_factory=dict)
    caveats: list = field(default_factory=list)

    def save(self):
        RESULTS_DIR.mkdir(exist_ok=True)
        out = RESULTS_DIR / f"{self.platform}.json"
        out.write_text(json.dumps(asdict(self), indent=2))
        print(f"Saved results -> {out}")
