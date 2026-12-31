#!/usr/bin/env bash
# Small compile-only checks of limits and error messages.
mkdir -p /opt/b; cp /vol/toolchain/blood /opt/b/; tar -C /opt/b -xzf /vol/toolchain/std-store.tgz; export PATH=/opt/b:$PATH
try() { echo "--- $1"; d=$(mktemp -d); cd $d; printf 'Package { name: "t", ffi: Ffi {} }\n' > package.blood; { echo "namespace t"; cat; } > k.blood
  blood build t --emit=cubin --gpu-arch=${ARCH:-sm_90a} -o k.cubin 2>&1 | grep -v 'ptxas info' | head -${LINES_MAX:-7}; echo "exit=${PIPESTATUS[0]}"; }
BODY='let i = std.gpu.global_id_x().to_u64()
    y[i] = y[i].sqrt() / (y[i] + 1.0)
}'
try "budget max_regs 4 (should fail)" <<< "@budget(max_regs: 4)
@kernel
pub fn k(y: std.gpu.Ptr<f64>) { $BODY"
try "budget max_regs 200 (should pass)" <<< "@budget(max_regs: 200, max_spills: 0, max_stack: 0)
@kernel
pub fn k(y: std.gpu.Ptr<f64>) { $BODY"
try "slice kernel parameter" <<< '@kernel
pub fn k(mut y: [f64]) { y[0] = 1.0 }'
try "read-only slice kernel parameter" <<< '@kernel
pub fn k(x: [f64], y: std.gpu.Ptr<f64>) { y[0] = x[0] }'
try "f64 exp" <<< '@kernel
pub fn k(y: std.gpu.Ptr<f64>) { y[0] = y[0].exp() }'
try "f64 pow" <<< '@kernel
pub fn k(y: std.gpu.Ptr<f64>) { y[0] = y[0].pow(1.4) }'
try "f64 sin" <<< '@kernel
pub fn k(y: std.gpu.Ptr<f64>) { y[0] = y[0].sin() }'
try "local fixed array in kernel" <<< '@kernel
pub fn k(y: std.gpu.Ptr<f64>) {
    let a: [f64; 8] = [0.0; 8]
    for i in 0..8 { a[i] = y[i] }
    y[std.gpu.tid_x().to_u64()] = a[(std.gpu.tid_x() & 7).to_u64()]
}'
try "generic @device function" <<< '@device
priv fn twice<T: Copy>(x: T) -> T { x }
@kernel
pub fn k(y: std.gpu.Ptr<f64>) { y[0] = twice<f64>(y[0]) }'
ARCH=sm_90 try "arch sm_90" <<< "@kernel
pub fn k(y: std.gpu.Ptr<f64>) { $BODY"
