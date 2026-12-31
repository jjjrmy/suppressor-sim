#!/usr/bin/env bash
# Workaround through BLOOD_NVPTX_CC: stop clang turning short branches into always-executed code.
exec clang-23 -mllvm -speculate-one-expensive-inst=false -mllvm -phi-node-folding-threshold=0 -mllvm -two-entry-phi-node-folding-threshold=0 -mllvm -enable-gvn-hoist=false -mllvm -spec-exec-max-speculation-cost=0 "$@"
