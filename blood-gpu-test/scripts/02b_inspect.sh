#!/usr/bin/env bash
cd /vol/asm
for f in heat_checked heat_wrap heat_fast heat_fma cuda_heat_nofma cuda_heat_fma euler_checked euler_bounds euler_wrap euler_fast euler_fma cuda_euler_nofma cuda_euler_fma cuda_euler_bounds_nofma; do
  c() { grep -cE "$1" $f.ptx; }
  n=/tmp/$f.asm; cuobjdump -sass $f.cubin > $n 2>/dev/null || true
  g() { grep -cE "$1" $n; }
  echo "$f ptx: lines=$(wc -l < $f.ptx) trap=$(c '^\s*(@.*)?trap;') fma.f64=$(c 'fma\..*f64') mul.f64=$(c 'mul\..*f64') add.f64=$(c '(add|sub)\..*f64') div.f64=$(c 'div\..*f64') sqrt=$(c 'sqrt\..*f64') ld.f64=$(c 'ld\.global.*(f64|b64)') bra=$(c '\bbra\b') | sass: insns=$(g '/\*[0-9a-f]{4,}\*/') DFMA=$(g DFMA) DMUL=$(g DMUL) DADD=$(g DADD) LDG=$(g LDG) CALL=$(g 'CALL') BRA=$(g BRA) BPT=$(g BPT)"
done
cmp euler_checked.ptx euler_wrap.ptx | head -1; cmp heat_checked.ptx heat_wrap.ptx | head -1; cmp heat_wrap.ptx heat_fast.ptx; cmp euler_wrap.ptx euler_fast.ptx | head -1
echo; grep -c 'llvm.trap()' *.ll; grep -c 'with.overflow' *.ll
echo "--- does an older clang fuse f64 with -ffp-contract=fast on the same IR?"
apt-get install -yqq --no-install-recommends clang-20 >/dev/null 2>&1; 
for cc in clang-20 clang-23; do for m in off fast; do $cc -O3 -ffp-contract=$m --target=nvptx64-nvidia-cuda -march=sm_90a -S -o /tmp/t.ptx euler_fast.ll 2>/tmp/err || head -3 /tmp/err
echo "$cc -ffp-contract=$m fma.f64=$(grep -c 'fma.*f64' /tmp/t.ptx)"; done; done
