# Node proxy vs Go proxy under load

Run on 2026-12-12 on a local minikube cluster (Kubernetes 1.37, Docker driver). The
Docker VM had 2 CPUs and 4 GB of memory, and k6, both proxies, the tenant pods and the
API server all shared them. Read these as a comparison of the two proxies on the same
small machine, not as what either would do in production.

## Setup

- Two dummy tenants from [backends.yaml](backends.yaml), each with 2 `whoami` pods.
- The Node proxy (`k8s/bootstrap/reverse-proxy.yaml`, current `sticky-proxy.js`) in
  `platform`, and the Go proxy (`k8s/proxy/overlays/local`, same image as `proxy/`) in its
  own namespace, both at 1 replica so they are compared like for like.
- k6 as a Job inside the cluster, at a fixed 200 requests a second for 30 seconds
  (`run.sh <name> 50 30s 200`). Each virtual user keeps its cookies, and every response is
  checked for status 200 and for coming from the same pod as that user's first request.
- 8 runs per proxy, alternating Node and Go, 30 seconds apart.

## Results

| | Node proxy | Go proxy |
|---|---|---|
| Median latency, median of all 8 runs | 2.14 ms | **0.68 ms** |
| Undisturbed runs (no dropped requests) | 4 of 8 | 5 of 8 |
| Median latency, median of undisturbed runs | 2.04 ms | **0.54 ms** |
| p95, median of undisturbed runs | 6.11 ms | **1.26 ms** |
| p99, median of undisturbed runs | 29.5 ms | **3.0 ms** |
| Requests moved to another pod | 0 | 0 |
| Failed requests, all runs | 0 | 2 of 39,386 |

"Undisturbed" means k6 sent every request with none dropped. The medians across all 8 runs
are dominated by the stalls described below, so only the median latency is given for them.

Per run (`summarize.py` output, latencies in ms):

```
proxy rnd   req/s dropped   p50 ms   p95 ms   p99 ms   max ms  failed
go      1    48.9    4349     0.79  2380.00  3370.00   4870.0  0 out of 1539
go      2   137.7    1383     1.10   311.73  1900.00   4600.0  0 out of 4418
go      3   200.0       0     0.51     1.17     2.54     16.1  0 out of 6001
go      4    61.0    1743     0.94   867.19  4930.00  22920.0  2 out of 3425
go      5   193.1       0     1.18    41.49   126.66   1110.0  0 out of 6000
go      6   200.0       0     0.49     1.08     2.11     13.1  0 out of 6001
go      7   200.0       0     0.56     1.26     3.20     28.9  0 out of 6001
go      8   200.0       0     0.54     1.39     3.03     19.1  0 out of 6001
node    1   200.0       0     2.22     6.74    32.32    102.7  0 out of 6001
node    2   199.4      20     1.80     5.22    40.68    389.3  0 out of 5981
node    3    49.9    4504     2.30 14170.00 21210.00  21450.0  0 out of 1497
node    4   200.0       0     2.13    15.77    96.13    249.1  0 out of 6001
node    5    34.0    4978     2.42 21590.00 24810.00  24820.0  0 out of 1023
node    6   200.0       0     1.73     4.88    22.64    102.9  0 out of 6001
node    7    69.2    2569     2.15    31.93 22410.00  24070.0  0 out of 3405
node    8   200.0       0     1.96     5.48    26.72     87.4  0 out of 6001
```

## What it says

- **The Go proxy is about 4x faster at the median and 10x at p99 when nothing else gets
  in the way, and 3x at the median across all runs.** The Node proxy asks the API server for the tenant's Endpoints on every
  request. The Go proxy keeps them in memory from an EndpointSlice watch, so a request is a
  map lookup and makes no API call.
- **Stickiness held under load for both.** No request in any run went to a different pod
  from its user's first one.
- **Half the runs were disturbed, for both proxies.** In those runs everything stalled for
  several seconds at once, k6 could not keep up the rate, and the tenant pods' own readiness
  probes timed out (the cluster events show it). The host had about 1.5 GB of its 15 GB free
  and the VM only 2 CPUs, so I read these as the machine pausing, not as either proxy. I did
  not prove that. The Go proxy's 2 failed requests were both in its worst stall (round 4),
  when the tenant pods were being marked not ready.

## What the first attempts got wrong

- **The old script never tested stickiness.** k6 clears each virtual user's cookies
  between iterations by default, so every request was a first request and got a random
  pod. With the new same-pod check, the first run showed 49% of requests "moving". The
  script now sets `noCookiesReset: true`.
- **Flat-out runs measured the machine, not the proxy.** With 50 users sending as fast as
  they could, the same proxy went from 22 to 4,245 requests a second between runs, and the
  load average reached about 10 on 2 CPUs. That is why these runs use a fixed rate.
