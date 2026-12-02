#!/usr/bin/env python3
"""Host load, RLN request time and the LEZ sequencer, per 10 min from T0.

  host_report.py <collect-dir>

Reads what harness.sh run and collect leave:
  host/vm.tsv        the Docker VM, every 5 s (docker/hoststats.sh)
  host/mac.tsv       the macOS host, every 30 s (lib/macstats.sh)
  q_rln_p{5,9,99}.json, q_rln_count.json
                     logos_delivery_rln_request_duration_seconds per 10-min step
  q_lez.json         the sequencer's own metrics, per minute
"""
import json
import os
import sys
from collections import defaultdict

STEP = 600


def rows(path):
    if not os.path.exists(path):
        return []
    with open(path) as f:
        head = f.readline().rstrip("\n").split("\t")
        out = []
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) == len(head):
                try:
                    out.append({k: float(v) for k, v in zip(head, p)})
                except ValueError:
                    pass
        return out


def series(path):
    """The result list of a promq.sh dump; [] when it holds an error."""
    if not os.path.exists(path):
        return []
    try:
        with open(path) as f:
            return json.load(f)["data"]["result"]
    except (ValueError, KeyError):
        return []


def window(t, t0):
    return int((t - t0) // STEP)


def end_min(ts, t0):
    """Minutes from T0 to the end of a 10-min query step."""
    return int(round((float(ts) - t0) / 60))


def label(w):
    return f"T0+{w * STEP // 60:>3}"


def vm(d, t0):
    r = rows(os.path.join(d, "host", "vm.tsv"))
    if len(r) < 2:
        print("== Docker VM: no samples\n")
        return
    cpu = ("user", "nice", "system", "idle", "iowait", "irq", "softirq", "steal")
    agg = defaultdict(lambda: defaultdict(list))
    for a, b in zip(r, r[1:]):
        dt = {k: b[k] - a[k] for k in cpu}
        tot = sum(dt.values())
        if tot <= 0:
            continue
        w = window(b["t"], t0)
        agg[w]["busy"].append(100 * (tot - dt["idle"] - dt["iowait"]) / tot)
        agg[w]["iowait"].append(100 * dt["iowait"] / tot)
        agg[w]["steal"].append(100 * dt["steal"] / tot)
        agg[w]["run"].append(b["procs_running"])
        agg[w]["avail"].append(b["mem_avail_kb"] / 2**20)
        agg[w]["swap"].append((b["swap_total_kb"] - b["swap_free_kb"]) / 2**20)
    ncpu, total = int(r[0]["ncpu"]), r[0]["mem_total_kb"] / 2**20
    print(f"== Docker VM ({ncpu} CPUs, {total:.1f} GiB), per 10 min: "
          "CPU busy % of all CPUs mean/max, iowait and steal % mean, "
          "runnable mean/max, memory available GiB min, swap used GiB max")
    for w in sorted(agg):
        a = agg[w]
        mean = lambda k: sum(a[k]) / len(a[k])
        print(f"{label(w)}  busy {mean('busy'):5.1f} / {max(a['busy']):5.1f}  "
              f"iowait {mean('iowait'):4.1f}  steal {mean('steal'):4.1f}  "
              f"run {mean('run'):5.1f} / {max(a['run']):3.0f}  "
              f"avail {min(a['avail']):5.2f}  swap {max(a['swap']):5.2f}")
    print()


def mac(d, t0):
    r = rows(os.path.join(d, "host", "mac.tsv"))
    if not r:
        print("== macOS host: no samples\n")
        return
    agg = defaultdict(list)
    for s in r:
        agg[window(s["t"], t0)].append(s)
    print("== macOS host, per 10 min: CPU busy % mean/max, load1 mean/max, "
          "free memory % min, compressor GiB max, swap used GiB max")
    for w in sorted(agg):
        a = agg[w]
        busy = [100 - s["cpu_idle"] for s in a]
        load = [s["load1"] for s in a]
        print(f"{label(w)}  busy {sum(busy) / len(busy):5.1f} / {max(busy):5.1f}  "
              f"load {sum(load) / len(load):5.1f} / {max(load):5.1f}  "
              f"free {min(s['free_pct'] for s in a):3.0f}%  "
              f"compressor {max(s['mem_compressor_mib'] for s in a) / 1024:5.1f}  "
              f"swap {max(s['swap_used_mib'] for s in a) / 1024:5.1f}")
    print()


def rln(d, t0):
    quant = {}
    for q in ("5", "9", "99"):
        for s in series(os.path.join(d, f"q_rln_p{q}.json")):
            m = s["metric"]
            key = (m.get("rln", "?"), m.get("method", "?"))
            for ts, v in s.get("values", []):
                quant.setdefault(key, defaultdict(dict))[end_min(ts, t0)][q] = float(v)
    count = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    for s in series(os.path.join(d, "q_rln_count.json")):
        m = s["metric"]
        key = (m.get("rln", "?"), m.get("method", "?"))
        for ts, v in s.get("values", []):
            count[key][end_min(ts, t0)][m.get("outcome", "?")] += float(v)
    if not quant and not count:
        print("== RLN request time: no data (a delivery build without the histogram?)\n")
        return
    print("== RLN request time, request to reply as the node sees it, all nodes, "
          "over the 10 min ending at each step: p50 / p90 / p99 ms; requests ok / error / timeout")
    fmt = lambda v: "    -" if v is None or v != v else f"{v * 1000:5.0f}"
    for key in sorted(set(quant) | set(count)):
        print(f"-- {key[0]} {key[1]}")
        q, c = quant.get(key, {}), count.get(key, {})
        for w in sorted(set(q) | set(c)):
            p = q.get(w, {})
            n = c.get(w, {})
            print(f"T0+{w:>3}  {fmt(p.get('5'))} / {fmt(p.get('9'))} / {fmt(p.get('99'))}  "
                  f"{n.get('ok', 0):6.0f} / {n.get('error', 0):4.0f} / {n.get('timeout', 0):4.0f}")
    print()


def lez(d, t0):
    data = series(os.path.join(d, "q_lez.json"))
    if not data:
        print("== LEZ sequencer metrics: no data\n")
        return
    print(f"== LEZ sequencer metrics ({len(data)} series, histogram buckets left out): "
          "value at T0+0 h, each hour, and the end")
    hours = sorted({window(float(ts), t0) // 6 for s in data for ts, _ in s["values"]})
    for s in sorted(data, key=lambda s: sorted(s["metric"].items())):
        m = dict(s["metric"])
        name = m.pop("__name__", "?")
        if name.endswith("_bucket"):  # in q_lez.json; _sum and _count are printed
            continue
        for k in ("job", "instance", "addr", "node", "kind"):
            m.pop(k, None)
        labels = ",".join(f"{k}={v}" for k, v in sorted(m.items()))
        by_hour = {}
        for ts, v in s["values"]:
            by_hour.setdefault(window(float(ts), t0) // 6, float(v))
        last = float(s["values"][-1][1])
        vals = " ".join(f"{by_hour[h]:.4g}" if h in by_hour else "-" for h in hours)
        print(f"{name}{{{labels}}}  {vals}  end {last:.4g}")
    print()


def main(d):
    try:
        t0 = float(open(os.path.join(d, "t0")).read())
    except (OSError, ValueError):
        sys.exit(f"{d}/t0 missing")
    vm(d, t0)
    mac(d, t0)
    rln(d, t0)
    lez(d, t0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
