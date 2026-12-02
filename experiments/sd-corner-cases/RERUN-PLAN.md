# Service-discovery corner cases: re-run on fresh pins (plan)

Goal: re-check the most severe findings of the 2026-11-09 campaign
([`SUMMARY.md`](SUMMARY.md)) on the current release set, and test whether
several bootstraps lift finding 1.

## Pins

Derived from logos-delivery-module master, nothing overridden except
logoscore-cli (as before).

| Component | Before (2026-11-09) | Now |
|---|---|---|
| logos-delivery-module | `586e1a38` | `acfe1027` (v0.4.0) |
| logos-delivery | `6b1f3a09` | `686d3b78` (nim-libp2p v2.5.1) |
| libp2p_module | `33e3c7a7` (v1.0.0) | `63275942` (v1.1.1) |
| nim-libp2p inside libp2p_module | `1b893898` | `e111fe48` (80 commits later) |
| openmetrics-module | lock | `5dbca244` |
| rln_module / rln_lez_module / allocator client | not built | `3ecb3ee3` / `215be96b` / `e9cef124` (required by delivery_module 0.4.0, RLN stays off) |
| logoscore-cli | `665ac28b` | `665ac28b` |

Image: `logos-sim:sd-acfe1027`, harness branch `experiment/sd-fresh-pins`.

### What changed under the findings (nim-libp2p `1b893898..e111fe48`)

| Finding | Possibly affected by |
|---|---|
| 1 bootstrap saturation | #3134 non-blocking kad bootstrap, #3135 stop retrying unreachable peers during bootstrap, #3180 probed peers rotate full buckets; libp2p_module `start` no longer waits for the bootstrap (new `kadWaitBootstrap`) |
| 2 ticket window | `advertiser.nim` +203/-93, `registrar.nim` +63/-39 (#3117 admit the registering peer, #3125 drop service tables with their ads); the diff does not touch the ticket window or the rejected-ticket path |
| 3 daemon segfault | none in libp2p_module's call layer (`callSync` unchanged); #3168 UTC log timestamps (localtime race) |
| 4 multi-service wait | none: the diff does not touch the IP tree or its score |
| 9 lookup timeout | `discoverer.nim` +103/-26 (#3108 query closer peers within the same lookup) |
| 10 start hang | #3134, #3135, #3171/#3185 liveness spin fix |

## Which cases found the most

| Case | Findings | Severe ones (1–4) |
|---|---|---|
| C1 + C1b (hubs with 43 services, 87 nodes) | 1, 2, 3, 4, 9 | 1, 2, 3, 4 |
| C3 (scale ramp 30 → 99) | 2, 3, 5, 9, 10 | 2, 3 |
| C5 (C1b replay, registrar logging) | 2, 3, 4, 10 | 2, 3, 4 (mechanism) |
| C4 (departures) | 8, 9, 10 | none |
| C2 (flapping) | 6, 7 | none |

C1/C1b and C3 carry every severe finding. C2 and C4 are left out of this
round; C5's registrar logging patch does not apply to the new `registrar.nim`,
and C3's Prometheus registrar counters cover finding 2 without it.

## Runs

All 87–100 nodes, sequential lookers unless noted, same driver and analysis as
before. Run one at a time, nothing else on the host.

| Run | Based on | Change | Re-checks | Nodes / length |
|---|---|---|---|---|
| 0 smoke | `smoke` | none | image works: libp2p_module 1.1.1 with `mountServiceDiscovery`, delivery_module loads with the RLN chain | 5 / 5 min |
| R1 one default bootstrap | C1 (first attempt) | bootstrap without `P2P_MAX_CONNS` (100 → 50 inbound); keeps the 4 parallel lookers as the crash probe | 1, 10, 3 | 87 / 45 min |
| R2 three default bootstraps | R1 | 3 bootstraps at default limits, every member configured with all three (`joinAll`) | 1: does capacity add up or stay at one bootstrap's 50? | 89 / 45 min |
| R3 hub load | C1b | as committed (bootstrap at 400) | 2, 4, 9, 3 | 87 / 45 min |
| R4 scale ramp | C3 | no CPU burner | 2, 5, 9, 10 | 100 / 55 min |

About 3.5 h of runs plus teardown and collection.

### Pass / regress criteria

| Finding | Still there if |
|---|---|
| 1 | in R1, members past the bootstrap's 50th inbound end with an empty routing table and 0-record lookups |
| 2 | rejected / (rejected + confirmed) above 0 % past 60 nodes (R4) or in R3 |
| 3 | any logoscore daemon exits with SIGSEGV |
| 4 | a hub's second and later services reach findable about 15 min after its first (R3) |
| 9 | `Failed to lookup: timeout` on more than 1 % of rare-service lookups past 70 nodes |
| 10 | any agent logs `start FAILED` |

## Harness changes needed (beyond those already on the branch)

1. `gen_manifests.py`: cases `r1` (bootstrap without the `P2P_MAX_CONNS` env)
   and `r2` (three bootstrap groups with fixed keys and IPs, members `joinAll`).
2. Optional: the agent calls `kadWaitBootstrap 5000` once after `start` and logs
   the result, to see whether an isolated member now gets an error instead of
   silent success (finding 1's "every call reports success").

## Results (2026-12-01, runs 05:38–08:53 UTC)

Data: `out/collect/sdr-r{1..4}` (`sd_report.txt` beside each, sampler dumps in
`sampler/`). The probe ran with `KAD_WAIT_MS=60000`, not the 5000 planned
above, and that probe caused most of the crashes in R3 and R4 (see finding 3).
Treat R3 and R4 numbers as disturbed.

| Run | Nodes alive at end | Daemon segfaults | Probe-caused (about 60 s after the probe) |
|---|---|---|---|
| R1 | 84 / 87 | 2 | 0 |
| R2 | 85 / 89 | 3 | 2 |
| R3 | 51 / 87 | 30, both hubs included | 26 |
| R4 | 74 / 100 | 22 | 17 |

| Finding | Verdict | Evidence |
|---|---|---|
| 1 bootstrap saturation | **still there**; three bootstraps reduce it, they do not add up | R1: 29 of 84 nodes end with 0 routing-table peers (2 insertions, 1 eviction, 43 reseeds: one a minute, none succeed). They are exactly the 14 solo + 8 ctrl advertisers never found. R2: 18 of 85; with `joinAll` every member takes an inbound slot at all three. R3/R4 (bootstrap at 400): 0. |
| 2 ticket window | **still there** | Registrar rejected / decided: R1 48 %, R2 53 %, R4 48 % (65 % from 30 min, 60+ nodes). R3 11 % with a third of the nodes down. |
| 3 daemon segfault | **still there, now with a deterministic trigger** | A call that outlives the CLI's wait (the probe gave up after 35–41 s, the module kept waiting up to 60 s) segfaults the daemon when its late reply arrives, in 0–45 % of cases per run. Crashes without the probe: parallel lookers (R1 m73/m76 at about 10 min, R3 m73/m74), both R3 hubs (m1/m2 at about 2 min, their 43 adverts in flight, as in C5), 4 of 8 sequential lookers in R4 (m93/m96/m97/m98 at about 41 min, each after about 170 stale lookups), and R4 m61 with no stale request. |
| 4 multi-service wait | **still there** (R1/R2); not measurable in R3 (both hubs crashed at about 2 min) | A hub's 40 solo services, from its first ad: R1 median 20:37, p90 37:21, max 41:03; R2 median 27:04, 4 never found. |
| 9 lookup timeout | **still there** | `Failed to lookup: timeout`: R1 1.2 %, R2 4.3 %, R4 6.0 % of all lookups; R3 34 % (disturbed). |
| 10 start hang | **still there, rare** | R4 only: m56 (start replied ok, discovery never came up) and m89 (start `METHOD_FAILED`), both during the probe crash wave. R1–R3: 0. |

The `kadWaitBootstrap` probe does not tell an isolated node apart: it failed on
34–62 nodes per run with `METHOD_FAILED` / `RPC_FAILED` at 35–41 s, whether or
not the node had peers (R1 m10 failed with 19 outbound peers).

Next: re-run R3 and R4 with the probe at `KAD_WAIT_MS=5000` (the module's wait
is then 10 s) or without it.

## Rare among noise (2026-12-02, 08:47–09:23 UTC)

Manifest `rare` (61 nodes, 35 min): 56 nodes advertise and look up `sd/noise`
(every 60 s); at +16 min 2 nodes advertise `sd/rare`; one warm searcher (from
T0) and one cold searcher (from +16 min) look up only `sd/rare` every 10 s.
New probe (connected peers in both directions, no `kadWaitBootstrap`). Data:
`out/collect/sdr-rare`, image `logos-sim:sd-acfe1027` rebuilt with the new
probe (`5563a20e`).

- Run health: 0 daemon segfaults, 0 stale calls, all 58 lookers alive to the
  end; probe connected on every node within 0–8 s.
- `sd/rare`: both advertise calls returned in 73 / 247 ms; the next lookup of
  each searcher (1–2 s later) returned both providers, and every later lookup
  did too (100 %). Warm and cold searcher alike.
- `sd/noise`: time-to-findable from each provider's advertise median 0:39,
  p90 3:53, max 6:58. Every lookup returns 30 providers from 10 min on (the
  `F_lookup = 30` cap), so 54 % of lookups return a given provider. Per node,
  share of the other 55 seen so far: median 55 % at 5 min, 87 % at 15, 100 %
  at 30; 54 of 56 nodes at 100 % by 35 min (min 98 %).
- Lookup timeouts: 50 of 2282 (2.2 %).
- Registrar rejections: 45 of about 3000 responses (1.5 %), against R1's
  heavy rejections (finding 2).

Interpretation (not yet tested): a rare service in a single-service crowd
registers at once because its own service count at every registrar is 0, and 56 ads keep occupancy low (C = 1000), so
`waitingTime` (`registrar.nim:107-109`) is near zero. The minutes-long waits
of R1/R4 would then come from many distinct services registering at once
(hub IP bound, ticket rejections), not from how many nodes advertise. Next
step to test it: the same run with noise as 56 distinct services.
