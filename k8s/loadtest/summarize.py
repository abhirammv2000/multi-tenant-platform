"""Summarise the fixed-rate k6 runs saved from run.sh output (python summarize.py <log>): one row per run, then medians per proxy."""
import re
import statistics
import sys

UNIT = {"µs": 0.001, "us": 0.001, "ms": 1.0, "s": 1000.0}


def ms(text):
    m = re.match(r"([\d.]+)(µs|us|ms|s)$", text)
    return float(m.group(1)) * UNIT[m.group(2)]


runs, cur = [], None
for line in open(sys.argv[1], encoding="utf-8"):
    head = re.match(r"=== (\w+) round (\d+)", line)
    if head:
        cur = {"proxy": head.group(1), "round": int(head.group(2)), "dropped": 0}
        runs.append(cur)
    elif cur is None:
        continue
    elif "http_req_duration" in line and "p(99)" in line:
        for key in ("med", "p(95)", "p(99)", "max"):
            cur[key] = ms(re.search(re.escape(key) + r"=(\S+)", line).group(1))
    elif line.strip().startswith("http_reqs"):
        cur["rps"] = float(re.search(r"([\d.]+)/s", line).group(1))
    elif "dropped_iterations" in line:
        cur["dropped"] = int(re.search(r"\.+: (\d+)", line).group(1))
    elif line.strip().startswith("http_req_failed"):
        cur["failed"] = re.search(r"(\d+) out of (\d+)", line).group(0)

runs = [r for r in runs if "rps" in r and "med" in r]  # skip a run still in progress
print(f"{'proxy':5} {'rnd':>3} {'req/s':>7} {'dropped':>7} {'p50 ms':>8} {'p95 ms':>8} {'p99 ms':>8} {'max ms':>8}  failed")
for r in sorted(runs, key=lambda r: (r["proxy"], r["round"])):
    print(f"{r['proxy']:5} {r['round']:>3} {r['rps']:>7.1f} {r['dropped']:>7} {r['med']:>8.2f} {r['p(95)']:>8.2f} "
          f"{r['p(99)']:>8.2f} {r['max']:>8.1f}  {r['failed']}")
print()
for proxy in ("node", "go"):
    rs = [r for r in runs if r["proxy"] == proxy]
    clean = sum(r["dropped"] == 0 for r in rs)
    print(f"{proxy}: {len(rs)} runs, {clean} with no dropped requests; median of runs: "
          + ", ".join(f"{k} {statistics.median(r[k] for r in rs):.2f} ms" for k in ("med", "p(95)", "p(99)")))
