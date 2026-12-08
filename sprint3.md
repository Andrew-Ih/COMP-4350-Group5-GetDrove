# Sprint 3

> Back to [README](README.md) · Previous: [Sprint 2](sprint2.md) · Milestone: [Sprint 3](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/milestone/3) · Board: [GetDrove project](https://github.com/users/Andrew-Ih/projects/3)

| | |
|---|---|
| [Load testing](#load-testing) | JMeter at 20 and 50 users, results and the bottleneck |

## Load testing

Full report: [Load test, Sprint 3](docs/performance/load-test-sprint3.md) ([#191](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/191)). Test plan and how to run it: [`load-tests/`](load-tests/README.md).

We ran JMeter on the full stack, capped to the live server's size (2 cores, production memory limits), and seeded at our planned size: 500 users and 100 trips at the morning peak.

| | Baseline, 20 users | Peak, 50 users for 5 min |
|---|---|---|
| Throughput | 200 / min | 499 / min |
| 95th percentile | 114 ms | 94 ms |
| Errors | 0% | 0% |

Every target in the [non-functional expectations](docs/product/non-functional.md) is met. At the 95th percentile, in the slower of the two runs: detour quotes take 50 ms against a 1 s target, every screen is under 1 s (the slowest, search, is 367 ms), and route computation takes 142 ms against a 3 s target. The bottleneck is **trip search**, which calls Accounts, then Routing, then Payments once per matching trip. We profiled it in [#192](https://github.com/Andrew-Ih/COMP-4350-Group5-GetDrove/issues/192) ([report](docs/performance/profiling-search.md)): remembering pickup road names in Routing and pricing all matching trips in one Payments call doubled search throughput at 10 searches at once and halved its median time.
