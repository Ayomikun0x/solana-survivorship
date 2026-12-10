# Intake log — 2026-12-10T21:28:16Z UTC

## Window 0-1h (max 6 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 57 kept so far in window
  p4: 20 returned, 76 kept so far in window
  p5: 20 returned, 96 kept so far in window
  p6: 20 returned, 116 kept so far in window
  window total: 120 returned, 116 kept

## Window 1-2h (max 6 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  p5: 20 returned, 100 kept so far in window
  p6: 20 returned, 120 kept so far in window
  window total: 120 returned, 120 kept

## Window 2-4h (max 6 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  p5: 20 returned, 100 kept so far in window
  p6: 20 returned, 119 kept so far in window
  window total: 120 returned, 119 kept

## Window 4-8h (max 5 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 39 kept so far in window
  p3: 20 returned, 59 kept so far in window
  p4: 20 returned, 79 kept so far in window
  p5: 20 returned, 99 kept so far in window
  window total: 100 returned, 99 kept

## Window 8-12h (max 4 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  window total: 80 returned, 80 kept

## Window 12-24h (max 5 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  p5: 20 returned, 100 kept so far in window
  window total: 100 returned, 100 kept

## Window 24-36h (max 4 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 60 kept so far in window
  window total: 80 returned, 60 kept

## Window 36-48h (max 4 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  window total: 80 returned, 80 kept

## Window 48-72h (max 4 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  p3: 20 returned, 60 kept so far in window
  p4: 20 returned, 80 kept so far in window
  window total: 80 returned, 80 kept

## Window 72-96h (max 2 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  window total: 40 returned, 40 kept

## Window 96-120h (max 2 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  window total: 40 returned, 40 kept

## Window 120-168h (max 2 pages)
  p1: 20 returned, 20 kept so far in window
  p2: 20 returned, 40 kept so far in window
  window total: 40 returned, 40 kept

## Window 168-240h (max 1 pages)
  p1: 20 returned, 20 kept so far in window
  window total: 20 returned, 20 kept

## Window 240-336h (max 1 pages)
  p1: 20 returned, 20 kept so far in window
  window total: 20 returned, 20 kept

## Summary
- Started: 2026-12-10T21:28:16Z UTC, finished: 2026-12-10T21:29:21Z UTC
- Total pools captured: 1014
- Total returned across windows: 1040
- Duplicates removed: 26
- Gaps/errors: 0

## Honesty caveats
- This is a stated sample, not a full census: per-window page caps mean each
  window contributes only its newest pools (sort=pool_created_at_desc).
- Oldest windows under-represent deaths: CoinGecko's discovery index sheds
  dead pools as they age, so the 7–14d bands are biased toward survivors.
- No intake filtering was applied on reserve, volume, FDV or any other
  current-state field; pools were taken in API return order.
- reserve_in_usd / fdv_usd are snapshots at intake time, context only.
