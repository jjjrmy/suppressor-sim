#!/usr/bin/env bash
# Small correctness runs on a GPU. Nothing is compiled here.
set -uo pipefail
nvidia-smi --query-gpu=name,driver_version,compute_cap,clocks.sm,clocks.max.sm,memory.total --format=csv; nvidia-smi | grep -o 'CUDA Version: [0-9.]*'
B=/tmp/bin; cp -r /vol/bin $B; cd /tmp
C=$B/check
timeout 60 $B/blood_smoke; echo "smoke exit=$?"
$C table 64 s64.bin
for v in blood_heat_checked blood_heat_wrap blood_heat_fast blood_heat_fma cuda_heat_nofma cuda_heat_fma; do
  timeout 60 $B/$v 64 200 1 s64.bin $v.bin >/dev/null; echo -n "$v exit=$? "; $C heat 64 200 $v.bin; done
$C diff cuda_heat_nofma.bin blood_heat_checked.bin; $C diff cuda_heat_nofma.bin blood_heat_wrap.bin; $C diff cuda_heat_nofma.bin blood_heat_fast.bin; $C diff cuda_heat_fma.bin blood_heat_fma.bin; $C diff cuda_heat_nofma.bin cuda_heat_fma.bin
E="blood_euler_checked blood_euler_bounds blood_euler_wrap blood_euler_fast blood_euler_fma cuda_euler_nofma cuda_euler_bounds_nofma cuda_euler_fma"
for v in $E; do
  timeout 60 $B/$v 256 16 16 0 0.1 512 1 $v.x.bin >/dev/null; echo -n "$v exit=$? "; $C sod 256 0.2 0 256 16 16 $v.x.bin | tail -1
  timeout 60 $B/$v 64 64 64 3 0.1 100 1 $v.b.bin >/dev/null || echo "$v ball FAILED"
done
for v in blood_euler_checked cuda_euler_nofma; do
  for n in 64 128 512; do timeout 60 $B/$v $n 16 16 0 0.1 $((n * 2)) 1 t.bin >/dev/null; echo -n "$v "; $C sod $n 0.2 0 $n 16 16 t.bin | tail -1; done
  timeout 60 $B/$v 16 256 16 1 0.1 512 1 t.bin >/dev/null; echo -n "$v "; $C sod 256 0.2 1 16 256 16 t.bin | tail -1
  timeout 60 $B/$v 16 16 256 2 0.1 512 1 t.bin >/dev/null; echo -n "$v "; $C sod 256 0.2 2 16 16 256 t.bin | tail -1
done
for s in x b; do for v in $E; do $C diff cuda_euler_nofma.$s.bin $v.$s.bin; done; $C diff cuda_euler_fma.$s.bin blood_euler_fma.$s.bin; done
