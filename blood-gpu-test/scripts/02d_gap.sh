#!/usr/bin/env bash
t() { local n="$1"; shift; clang-23 -O3 --target=nvptx64-nvidia-cuda -march=sm_90a "$@" -S -o /tmp/t.ptx /vol/asm/euler_wrap.ll 2>/tmp/e || head -2 /tmp/e; echo "probe $n: bra=$(grep -cw bra /tmp/t.ptx) selp=$(grep -c selp /tmp/t.ptx)"; }
A="-mllvm -speculate-one-expensive-inst=false"; P="-mllvm -phi-node-folding-threshold=0"; Q="-mllvm -two-entry-phi-node-folding-threshold=0"
t base; t A $A; t P $P; t Q $Q; t AP $A $P; t AQ $A $Q; t PQ $P $Q; t APQ $A $P $Q; t gvn $A $P $Q -mllvm -enable-gvn-hoist=false -mllvm -spec-exec-max-speculation-cost=0
export ONLY=gap; bash /work/scripts/02_compile.sh
