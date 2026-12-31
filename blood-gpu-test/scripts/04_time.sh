#!/usr/bin/env bash
# H100: correctness first, then timings. First batch of each process is warm-up and is dropped by summarize.py.
set -uo pipefail
bash /work/scripts/03_correct.sh
B=/tmp/bin; cd /tmp; $B/check table 256 s256.bin; $B/check table 32 s32.bin
HEAT="blood_heat_wrap cuda_heat_nofma blood_heat_checked blood_heat_fma cuda_heat_fma"
EUL="blood_euler_wrap cuda_euler_nofma blood_euler_checked blood_euler_bounds cuda_euler_bounds_nofma blood_euler_fma cuda_euler_fma"
echo TIMING; 
for round in 1 2 3; do
  for v in $HEAT; do timeout 60 $B/$v 256 400 11 s256.bin - | sed "s/^/T heat256 $v $round /"; done
  for v in $EUL; do timeout 60 $B/$v 256 256 256 3 0.05 10 11 - | sed "s/^/T euler256 $v $round /"; done
  for v in blood_heat_wrap cuda_heat_nofma; do timeout 60 $B/$v 32 5000 6 s32.bin - | sed "s/^/T heat32 $v $round /"; done
  nvidia-smi --query-gpu=clocks.sm,clocks.mem,power.draw,temperature.gpu --format=csv,noheader
done
