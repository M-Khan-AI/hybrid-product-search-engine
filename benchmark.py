#!/usr/bin/env python3
"""Benchmark the /search endpoint: latency + precision@K.

Usage:
    python benchmark/run_benchmark.py --base-url http://127.0.0.1:8000
Adjust RESULTS_KEY / ID_KEYS / NAME_KEYS below if your response shape differs.
"""
import argparse
import json
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RESULTS_KEY = "results"                    # list of hits; falls back to a top-level list
ID_KEYS = ("id", "product_id", "sku")
NAME_KEYS = ("name", "title", "product_name")


def fetch(url: str, timeout: float, retries: int = 3):
    """Return (parsed_json, latency_ms). Honours 429 Retry-After (not counted in latency)."""
    for _ in range(retries + 1):
        start = time.perf_counter()
        try:
            with urllib.request.urlopen(url, timeout=timeout) as resp:
                body = resp.read()
            return json.loads(body), (time.perf_counter() - start) * 1000
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After", 1)))
                continue
            raise
    raise RuntimeError("Still rate limited after retries; raise the limit or use --delay")


def first(d: dict, keys):
    for k in keys:
        if k in d:
            return d[k]
    return None


def is_relevant(hit: dict, spec: dict) -> bool:
    hid = first(hit, ID_KEYS)
    if hid is not None and str(hid) in {str(x) for x in spec.get("relevant_ids", [])}:
        return True
    name = str(first(hit, NAME_KEYS) or "").lower()
    return any(kw.lower() in name for kw in spec.get("relevant_keywords", []))


def percentile(values, p):
    s = sorted(values)
    idx = min(len(s) - 1, max(0, round(p / 100 * (len(s) - 1))))
    return s[idx]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--endpoint", default="/search")
    ap.add_argument("--param", default="q", help="query-string parameter name")
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--queries", default=str(Path(__file__).with_name("queries.json")))
    ap.add_argument("--out", default=str(Path(__file__).with_name("results.json")))
    ap.add_argument("--delay", type=float, default=0.0, help="seconds between requests (avoid rate limit)")
    ap.add_argument("--timeout", type=float, default=30.0)
    ap.add_argument("--warmup", type=int, default=1, help="untimed warm-up requests")
    args = ap.parse_args()

    queries = json.loads(Path(args.queries).read_text())["queries"]
    base = args.base_url.rstrip("/") + args.endpoint

    def url_for(q):
        return f"{base}?{urllib.parse.urlencode({args.param: q, 'limit': args.k})}"

    for _ in range(args.warmup):
        fetch(url_for(queries[0]["query"]), args.timeout)

    rows = []
    for spec in queries:
        data, ms = fetch(url_for(spec["query"]), args.timeout)
        hits = data.get(RESULTS_KEY, []) if isinstance(data, dict) else data
        top = hits[: args.k]
        rel = sum(is_relevant(h, spec) for h in top)
        rows.append({
            "id": spec["id"], "query": spec["query"], "latency_ms": round(ms, 1),
            "returned": len(top), "relevant_in_topk": rel,
            "precision_at_k": rel / args.k,   # divide by K, so short result lists are penalised
        })
        time.sleep(args.delay)

    lat = [r["latency_ms"] for r in rows]
    summary = {
        "k": args.k, "queries": len(rows),
        "latency_ms": {
            "mean": round(statistics.mean(lat), 1), "p50": round(percentile(lat, 50), 1),
            "p95": round(percentile(lat, 95), 1), "max": round(max(lat), 1),
        },
        f"mean_precision_at_{args.k}": round(statistics.mean(r["precision_at_k"] for r in rows), 3),
    }

    print(f"{'ID':<5}{'ms':>8}{'P@'+str(args.k):>7}  Query")
    for r in rows:
        print(f"{r['id']:<5}{r['latency_ms']:>8.1f}{r['precision_at_k']:>7.2f}  {r['query']}")
    print("\n" + json.dumps(summary, indent=2))

    Path(args.out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=2))
    print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()