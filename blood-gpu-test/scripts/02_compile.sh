#!/usr/bin/env bash
# Compile every variant on CPU: Blood host binaries with embedded cubins, PTX, ptxas -v logs, and the CUDA C++ builds.
set -uo pipefail
mkdir -p /opt/b /vol/bin /vol/asm /tmp/v; cp /vol/toolchain/blood /opt/b/; tar -C /opt/b -xzf /vol/toolchain/std-store.tgz
export PATH=/opt/b:$PATH BLOOD_GPU_ARCH=sm_89,sm_90a
blood --version
[ -n "${PROBE:-}" ] && { blood map --sig 'std.sys.Clock*' | head -20; blood map --sig 'std.bytes.load_u64_le'; }
chmod +x /work/scripts/*.sh
variant() { # variant <program> <name> <wrap?> <bounds?> <fast?>
  local d=/tmp/v/$2; rm -rf $d; mkdir -p $d; cp /work/blood/$1/* $d/
  if [ "$1" != smoke ]; then
    [ "$3" = trap ] && sed -i 's|^//WRAP|@overflow(trap)|' $d/kernel.blood   # default for kernels is wrap
    [ "$4" = 1 ] && sed -i 's|//BOUNDS ||' $d/kernel.blood
    if [ "$5" = 1 ]; then sed -i -E 's/^@(KERNEL|kernel)$/@kernel(fast_math: true)/' $d/kernel.blood; else sed -i 's/^@KERNEL$/@kernel/' $d/kernel.blood; fi
  fi
  [ "${6:-}" = guard ] && sed -i -e '/\/\/PLAIN/d' -e 's|//GUARD ||' $d/kernel.blood
  [ "${6:-}" = keep ] && sed -i -e '/\/\/PLAIN/d' -e 's|//KEEP ||' $d/kernel.blood
  cd $d; echo "=== blood $2"
  local s=$(date +%s.%N)
  BLOOD_GPU_ARCH=sm_90a BLOOD_NVPTX_DUMP_LL=/vol/asm/$2.ll BLOOD_NVPTX_DUMP_PTX=/vol/asm/$2.ptx BLOOD_NVPTX_PTXAS_LOG=/vol/asm/$2.ptxas.txt \
    blood build $1 --emit=cubin --gpu-arch=sm_90a -o /vol/asm/$2.cubin 2>&1 | grep -v 'ptxas info'
  echo "cubin_build_exit=${PIPESTATUS[0]} seconds=$(echo "$(date +%s.%N) - $s" | bc)"
  s=$(date +%s.%N)
  blood build $1.main -o /vol/bin/blood_$2 2>&1 | tail -25
  echo "host_build_exit=${PIPESTATUS[0]} seconds=$(echo "$(date +%s.%N) - $s" | bc)"
  grep -E 'Function properties|registers|stack frame' /vol/asm/$2.ptxas.txt | sed 's/^ptxas info *: //'
}
cuda() { # cuda <program> <name> <flags...>
  local p=$1 n=$2; shift 2; echo "=== cuda $n: $*"; cd /tmp/v
  local s=$(date +%s.%N)
  nvcc -O3 -std=c++17 -gencode arch=compute_89,code=sm_89 -gencode arch=compute_90a,code=sm_90a "$@" -o /vol/bin/cuda_$n /work/cuda/$p.cu 2>&1 | grep -v '^$'
  echo "host_build seconds=$(echo "$(date +%s.%N) - $s" | bc)"
  s=$(date +%s.%N)
  nvcc -O3 -std=c++17 -arch=sm_90a -Xptxas -v "$@" -cubin -o /vol/asm/cuda_$n.cubin /work/cuda/$p.cu > /vol/asm/cuda_$n.ptxas.txt 2>&1
  echo "cubin_build seconds=$(echo "$(date +%s.%N) - $s" | bc)"
  nvcc -O3 -std=c++17 -arch=sm_90a "$@" -ptx -o /vol/asm/cuda_$n.ptx /work/cuda/$p.cu
  grep -E 'Function properties|registers|stack frame' /vol/asm/cuda_$n.ptxas.txt
}
command -v bc >/dev/null || { apt-get install -yqq bc >/dev/null 2>&1; }
g++ -O2 -o /vol/bin/check /work/cuda/check.cpp
for t in ${ONLY:-smoke heat euler cuda}; do case $t in
  smoke) variant smoke smoke 0 0 0 ;;
  heat) variant heat heat_checked trap 0 0; variant heat heat_wrap wrap 0 0; variant heat heat_fast wrap 0 1; BLOOD_NVPTX_CC=/work/scripts/clang_contract.sh variant heat heat_fma wrap 0 1 ;;
  euler) variant euler euler_checked trap 0 0; variant euler euler_bounds trap 1 0; variant euler euler_wrap wrap 0 0; variant euler euler_fast wrap 0 1; BLOOD_NVPTX_CC=/work/scripts/clang_contract.sh variant euler euler_fma wrap 0 1 ;;
  gap) variant euler euler_keep wrap 0 0 keep; BLOOD_NVPTX_CC=/work/scripts/clang_contract.sh variant euler euler_keep_fma wrap 0 1 keep; variant euler euler_keep_checked trap 0 0 keep
       variant euler euler_guard wrap 0 0 guard; variant euler euler_wrap wrap 0 0
       BLOOD_NVPTX_CC=/work/scripts/clang_branch.sh variant euler euler_branch wrap 0 0
       BLOOD_NVPTX_CC=/work/scripts/clang_both.sh variant euler euler_branch_fma wrap 0 1
       cuda euler euler_nofma -fmad=false; cuda euler euler_fma -fmad=true; cuda euler euler_guard_nofma -fmad=false -DGUARD=1
       echo "=== clang CUDA C++"; cd /tmp/v
       mkdir -p /tmp/stub; : > /tmp/stub/curand_mtgp32_kernel.h  # clang wants this cuRAND header; the code uses none of it
       F="-O3 -std=c++17 -I/tmp/stub -x cuda --cuda-path=/usr/local/cuda-13.2 -ffp-contract=off -Wno-unknown-cuda-version"
       clang++-23 $F --no-offload-new-driver --offload-arch=sm_90a -o /vol/bin/clangcuda_euler_nofma /work/cuda/euler.cu -L/usr/local/cuda-13.2/lib64 -lcudart_static -ldl -lrt -lpthread 2>&1 | head -30
       clang++-23 $F --offload-arch=sm_90a --cuda-device-only -S -o /vol/asm/clangcuda_euler_nofma.ptx /work/cuda/euler.cu 2>&1 | head
       ptxas -v -arch=sm_90a /vol/asm/clangcuda_euler_nofma.ptx -o /vol/asm/clangcuda_euler_nofma.cubin 2>&1 | grep -E 'properties|registers|spill|error'
       cd /vol/asm; for f in euler_wrap euler_keep euler_keep_fma euler_keep_checked euler_guard euler_branch euler_branch_fma cuda_euler_nofma cuda_euler_guard_nofma cuda_euler_fma clangcuda_euler_nofma; do
         cuobjdump -sass $f.cubin > /tmp/x; echo "$f ptx: bra=$(grep -cw bra $f.ptx) div=$(grep -c 'div.*f64' $f.ptx) fma=$(grep -c 'fma.*f64' $f.ptx) sass: insns=$(grep -cE '/\*[0-9a-f]{4,}\*/' /tmp/x) CALL=$(grep -c CALL /tmp/x) BRA=$(grep -c BRA /tmp/x)"; done ;;
  branch) BLOOD_NVPTX_CC=/work/scripts/clang_branch.sh variant euler euler_branch wrap 0 0; BLOOD_NVPTX_CC=/work/scripts/clang_both.sh variant euler euler_branch_fma wrap 0 1
       variant euler euler_checked trap 0 0; variant euler euler_bounds trap 1 0; BLOOD_NVPTX_CC=/work/scripts/clang_contract.sh variant euler euler_fma wrap 0 1; cuda euler euler_bounds_nofma -fmad=false -DBOUNDS=1
       for f in euler_branch euler_branch_fma; do echo "$f ptx: bra=$(grep -cw bra /vol/asm/$f.ptx) fma=$(grep -c 'fma.*f64' /vol/asm/$f.ptx)"; done ;;
  cuda) for p in heat euler; do cuda $p ${p}_nofma -fmad=false; cuda $p ${p}_fma -fmad=true; done
        cuda euler euler_bounds_nofma -fmad=false -DBOUNDS=1 ;;
esac; done
ls -la /vol/bin
