# PC Host 性能指标页

Date: 2026-12-04

## Scope

Add a developer-only performance page derived from real `received_at` and
timing fields already stored in `pc_host/storage/host.db`.

No simulated values.  FPS here is trigger-limited, not the K230 maximum
inference rate; the page states this explicitly.

## Backend

`HostStore.performance(hours=24)`:

- reads frames in the selected window;
- computes real FPS from first/last valid timestamp;
- computes p50/p95 of inter-frame interval, inference, end-to-end, capture latency;
- returns status counts, frame count, valid count and span.

`GET /api/performance?hours=24` exposes it.

## Frontend

- New developer nav item `性能`.
- Cards: throughput, interval p50/p95, inference p50/p95, end-to-end p50/p95,
  capture latency p50/p95, valid frames / span.
- Window selector: 1h / 6h / 24h / 72h.
- Refresh button.

## Verified

```text
pytest pc_host/tests
56 passed, 1 warning, 7 subtests passed
```

Real data window at 2026-12-04 16:58 (last 1 hour):

```text
frames=21, valid=21, span_s=242.794, fps=0.082
interval_ms: p50=7757, p95=9297
inference_ms: p50=19, p95=20
total_ms: p50=2176, p95=2208
capture_latency_ms: p50=11, p95=11
status: ok=3, no_detection=18
```

Interpretation: the 0.082 fps is limited by the manual trigger cadence
(one product every ~8 s), not by the K230 inference chain.  The meaningful
figures are inference p50 19 ms and capture latency p50 11 ms.

Web: `http://127.0.0.1:8000` → 开发者模式 → 性能.