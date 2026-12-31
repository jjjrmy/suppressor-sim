#!/usr/bin/env bash
# clang_branch.sh and clang_contract.sh together.
exec /work/scripts/clang_contract.sh -mllvm -speculate-one-expensive-inst=false -mllvm -phi-node-folding-threshold=0 -mllvm -two-entry-phi-node-folding-threshold=0 -mllvm -enable-gvn-hoist=false -mllvm -spec-exec-max-speculation-cost=0 "$@"
