#!/usr/bin/env bash
# Build the branch's compiler from the pinned release, then seal its std-store.
set -euo pipefail
COMMIT=324484f4f9f714a41b69c97c3ae98d7ad7ae6d0f
nproc; free -g | head -2; grep -m1 'model name' /proc/cpuinfo
clang-23 --version | head -1
mkdir -p /vol/out /tmp/b && cd /tmp/b
git init -q src && cd src
git remote add origin https://github.com/anomalyco/blood
time git fetch -q --depth 1 origin $COMMIT
git checkout -q FETCH_HEAD
test "$(git rev-parse HEAD)" = "$COMMIT"
echo "commit $(git rev-parse HEAD)"

export BLOOD_SEED_DIR=/tmp/b/seed
bash .github/release/seed.sh linux-x86_64
export PATH=/tmp/b/seed:$PATH
blood --version

sh tools/stage-bootstrap-ws.sh /tmp/b/ws
cd /tmp/b/ws
echo "== stage 1 build"
SOURCE_DATE_EPOCH=0 /usr/bin/time -v blood build --db /tmp/b/stage1-db blood.drive.main -o /tmp/b/blood-pr 2> >(tee /tmp/b/time1.txt >&2)
grep -E 'Elapsed|Maximum resident' /tmp/b/time1.txt || true
/tmp/b/blood-pr --version
mkdir -p /vol/toolchain
cp /tmp/b/blood-pr /vol/toolchain/blood
sha256sum /vol/toolchain/blood
sync /vol/toolchain/blood

echo "== seal std-store with the new compiler"
rm -rf /tmp/b/std-store && mkdir /tmp/b/std-store
/usr/bin/time -v /tmp/b/blood-pr build --std-store /tmp/b/std-store 2> >(tee /tmp/b/time2.txt >&2)
grep -E 'Elapsed|Maximum resident' /tmp/b/time2.txt || true
tar -C /tmp/b -czf /vol/toolchain/std-store.tgz std-store
ls -la /vol/toolchain
