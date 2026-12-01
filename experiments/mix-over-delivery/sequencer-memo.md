# Memo: LEZ sequencer memory and CPU grow steadily over a 5 h RLN test run

> **Type:** memo / question, not a bug report. We don't know how realistic our setup is, or what scale the sequencer is meant to serve. We're sharing what we measured and asking whether it matches what you expect.

## TL;DR

During a 5 h 10 min Logos Delivery test run that used the LEZ standalone sequencer as the RLN registry chain:

- The sequencer's container memory went from **551 MiB to 2078 MiB**. The rate rose from **262 MiB/h in the first hour to 431–447 MiB/h in the last two**.
- Its CPU went from **9.7% to 28%** of one core.
- Through the whole run, the sequencer produced a constant **7,199 blocks/h** and saw a constant RLN workload. Membership count was fixed at 58 after the first 3 minutes, proof traffic was steady, and only 85 user transactions arrived in the whole run.
- So growth tracks **elapsed time and chain height**, not load. Memory added per block went from 37 KiB to 64 KiB, and CPU per block roughly tripled.
- The same pattern showed in three runs, at 331–402 MiB/h. Extrapolated, the sequencer passes 4 GiB in about 10 h of 500 ms blocks.

## Setup

| Item | Value |
|---|---|
| Sequencer | `logos-execution-zone` **v0.4.0-rc3** (`bafd07b`), built with `--features prove,standalone` (Bedrock mocked by `MockBedrockActor`, `lez/sequencer/service/src/lib.rs`). One sequencer. |
| Sequencer config | `block_create_timeout: 500ms` (2 blocks/s regardless of traffic), `max_num_tx_in_block: 20`, `mempool_max_size: 10000`, `home: "."` (inside the container's writable layer, no volume) |
| RLN | `logos-lez-rln`. Two registries, one for Relay and one for Mix RLN. All memberships are registered by one allocator node from its own payer. |
| Clients of the sequencer | 30 nodes with RLN memberships (20 mix nodes, 8 senders, 2 Core receivers) and the allocator. |
| Network | 34 delivery nodes in Docker on one machine: 20 mix nodes, 8 senders (4 Core, 4 Edge), 4 receivers (2 Core, 2 Edge). |
| Traffic | Each of the 8 senders sends 1 message every 20 s, 850 messages each, 6,800 in total (0.4 msg/s for the network). Each message goes through the mixnet and then Relay. |
| Host | Apple Silicon Mac (24 GB). Docker Desktop VM with 10 CPUs and 12 GB. aarch64 images. |
| Duration | 18,600 s (5 h 10 min). Sends run from about T0+21 min to T0+305 min. |

## RLN memberships

| What | Value |
|---|---|
| Memberships registered | **58**: 30 on the Relay registry (leaves 0–29) and 28 on the Mix registry (leaves 0–27) |
| When | All 58 between T0+0.5 min and T0+3 min. **None afterwards.** |
| User transactions applied by the sequencer, whole run | **85**: the 58 registrations plus funding and registry deployment (`mempool_transaction_application_time_seconds_count{origin=user,status=applied}`) |
| Transactions per block | 2.0 on average (74,570 over 37,240 blocks), so almost all are sequencer-internal |

The RLN trees stop growing after T0+3 min. What keeps growing is the chain, at 2 blocks/s.

## RLN proofs per hour, all nodes

Measured on the node side: the time from sending a request to the RLN module until its reply, as the histogram `logos_delivery_rln_request_duration_seconds{rln,method,outcome}`. Every request in the table succeeded; there were no errors or timeouts.

| Window (from T0) | Relay `generate_proof` | Relay `validate_proof` | Mix `generate_proof` | Mix `validate_proof` | Relay `get_epoch_quota` | Mix `get_membership_state` |
|---|---|---|---|---|---|---|
| 21–61 min (sends start) | 4,446 | 112,854 | 5,586 | 5,591 | 933 | 3,278 |
| 61–121 min | 6,214 | 156,922 | 8,601 | 8,604 | 1,430 | 3,362 |
| 121–181 min | 6,187 | 156,210 | 8,670 | 8,670 | 1,442 | 3,362 |
| 181–241 min | 6,502 | 164,080 | 8,695 | 8,697 | 1,448 | 3,364 |
| 241–301 min | 6,798 | 171,477 | 8,686 | 8,683 | 1,449 | 3,364 |
| 301–311 min (end) | 484 | 12,224 | 599 | 599 | 100 | 560 |
| **Total** | **30,631** | **773,767** | **40,838** | **40,845** | **6,802** | **17,290** |

Each hour carries about 6,200–6,800 Relay proofs, 8,700 Mix proofs and 165,000 Relay validations. That is close to constant.

Proof latency stayed flat for the whole run:

| Call | p50 | p90 | p99 |
|---|---|---|---|
| Mix `generate_proof` | 175–183 ms | 235–249 ms | 249 ms quiet, up to 874 ms |
| Mix `validate_proof` | 12–13 ms | 22–23 ms | 25–45 ms |
| Relay `generate_proof` | 292–398 ms | 784–870 ms | < 1 s (bucket bound) |
| Relay `validate_proof` | 19–21 ms | 52–71 ms | 115–200 ms |

## Sequencer request load

From the sequencer's own actor trace (`kameo::actor::kind` INFO lines) over the last 91 min of the run, 05:14–06:45 UTC:

| Message | Count | Rate |
|---|---|---|
| `executor::GetAccount` | 115,380 | ~21/s |
| `executor::ProduceBlock`, `bedrock::PublishBlock`, `storage::AtomicUpdate` | 10,921 each | 2/s |
| `executor::GetBlock` / `GetLastBlockId` | 10,374 | ~1.9/s |
| `executor::GetAccountBalance` | 91 | – |

We don't yet know how the node-side calls above map onto these sequencer messages, for example which RLN module calls read accounts.

## Sequencer memory and CPU per hour (run 12)

From `docker stats`, every ~30 s. Memory is the median of the first and last 6 samples in each hour.

| Hour | Blocks | Memory (MiB) | Growth MiB/h | KiB per block | Sequencer CPU (mean) | Mean block creation time |
|---|---|---|---|---|---|---|
| 0 | 7,199 | 319 → 577 | 262 | 37 | 9.7% | 11.8 ms |
| 1 | 7,199 | 561 → 886 | 328 | 47 | 13.3% | 10.2 ms |
| 2 | 7,199 | 859 → 1,233 | 379 | 54 | 18.2% | 9.9 ms |
| 3 | 7,199 | 1,220 → 1,544 | 326 | 46 | 22.1% | 9.8 ms |
| 4 | 7,199 | 1,527 → 1,968 | 447 | 64 | 26.9% | 10.1 ms |
| 5 (10 min) | – | 2,001 → 2,071 | 431 | 61 | 28.2% | – |

`block_creation_time_seconds` stays at about 10 ms, so making a block does not get slower. The extra CPU is spent somewhere else.

`mempool_size` was 0 throughout, and `mempool_failed_transactions_total` and `before_mempool_failed_transactions_total` were 0.

### Same pattern in other runs

| Run | Duration | Sequencer memory | Slope | Note |
|---|---|---|---|---|
| Run 10 | 5 h | 556 → 2,249 MiB | 402 MiB/h | same network, all senders Core |
| Run 11 | 3 h | 442 → 1,582 MiB | 398 MiB/h | collapse at about T0+130 min, with RPC timeouts against the sequencer. In that hour: **624 MiB/h, CPU 57%**. |
| Run 12 | 5 h 10 min | 551 → 2,078 MiB | 331 MiB/h | clean run, 100% delivery |

In run 11, extra request load (nodes retrying RPCs) roughly doubled the memory growth while the block rate stayed the same.

## What we checked, and what we can't tell

- **The mock Bedrock keeps no per-block history.** `setup_bedrock_actor` in standalone mode returns a fixed outcome, `lib` stays at slot 0, and `retry_pending_blocks_timeout` is only wired into the real Bedrock actor. We don't think this is a pile-up of unposted blocks, but we may be missing something about how the executor or storage treats blocks that are never finalized while `lib` stays at slot 0.
- **Heap or page cache?** `home` is inside the container's writable layer, so RocksDB files are cached by the kernel, and `docker stats` charges active file cache to the container. Part of the growth could be reclaimable cache rather than allocation. We haven't yet split `memory.stat` into `anon` and `file`, or measured the RocksDB directory size.
- **Why CPU rises with chain height** while block creation time and load stay flat is unexplained on our side.

## Questions for the sequencer team

1. **Target scale.** What is the sequencer meant to serve: memberships, blocks/s, RPC clients, request rate, uptime between restarts? Our setup has 58 memberships, 31 clients, about 21 account reads/s and 2 blocks/s. We don't know whether that is small or unusual.
2. **Is growth with chain height expected?** For example, block or state history held in memory, RocksDB caches, or indexes. Is there pruning or retention we should configure?
3. **What grows in CPU per block?** Is there work per block or per request that is O(chain length)?
4. **Is 500 ms blocks with the standalone or mock Bedrock a fair stand-in for production?** If not, what block time and setup should a test harness use?
5. **Recommended sizing and metrics.** Is there a memory budget for long-running sequencers? Could the sequencer export process RSS and DB size as metrics? It currently exports 251 series, but none for memory.

## How to reproduce

The harness is a Docker Compose setup with Prometheus scraping the sequencer's metrics on port 9000. The sequencer image is built from `logos-execution-zone` v0.4.0-rc3 with `--features prove,standalone`. We can share the manifest, the sequencer log and Prometheus dumps (`q_lez.json`, `stats.tsv`) on request.
