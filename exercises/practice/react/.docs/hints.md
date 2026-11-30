# Hints

## Watching computed values

When a callback behaves unexpectedly, consider whether dependent values are still being updated or have reached a stable state. Try a small graph with one input changing from `0` to `1`, two computed cells (`x + 1` and `x`), and a watched difference. Compare the watched value before and after the change, and inspect when its callback runs.
