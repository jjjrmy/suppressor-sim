#!/usr/bin/env bash
# Workaround used through BLOOD_NVPTX_CC: put LLVM's `contract` flag on f64 arithmetic so it can fuse into FMA.
a=("$@")
for i in "${!a[@]}"; do case "${a[$i]}" in *.ll)
  t=$(mktemp --suffix=.ll); sed -E 's/= (fmul|fadd|fsub|fneg|fdiv) double/= \1 contract double/' "${a[$i]}" > "$t"; a[$i]=$t ;; esac; done
exec clang-23 "${a[@]}"
