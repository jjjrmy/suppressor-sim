#!/usr/bin/env bash
# H100: does the Euler gap come from the flattened limiter branch? Results are checked for equality first.
set -uo pipefail
nvidia-smi --query-gpu=name,driver_version,clocks.sm --format=csv,noheader
B=/tmp/bin; cp -r /vol/bin $B; cd /tmp
V="blood_euler_wrap cuda_euler_nofma blood_euler_keep blood_euler_keep_checked blood_euler_branch blood_euler_guard cuda_euler_guard_nofma clangcuda_euler_nofma blood_euler_keep_fma blood_euler_branch_fma cuda_euler_fma"
for kind in 3 4; do for v in $V; do timeout 60 $B/$v 64 64 64 $kind 0.05 100 1 $v.bin >/dev/null || echo "$v FAILED"; done
  for v in $V; do echo -n "kind$kind "; $B/check diff cuda_euler_nofma.bin $v.bin; done; done
for v in blood_euler_keep blood_euler_branch blood_euler_keep_fma; do timeout 60 $B/$v 256 16 16 0 0.1 512 1 s.bin >/dev/null; echo -n "$v "; $B/check sod 256 0.2 0 256 16 16 s.bin | tail -1; done
for round in 1 2 3; do for kind in 3 4; do
  for v in $V blood_euler_checked blood_euler_bounds cuda_euler_bounds_nofma blood_euler_fma; do timeout 60 $B/$v 256 256 256 $kind 0.05 10 7 - | sed "s/^/T kind$kind $v $round /"; done
done; done
