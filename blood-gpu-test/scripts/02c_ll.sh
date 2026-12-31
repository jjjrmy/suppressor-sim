cd /vol/asm; grep -n 'add i32' -B12 -A6 smoke.ll | head -60
mkdir -p /opt/b; cp /vol/toolchain/blood /opt/b/; tar -C /opt/b -xzf /vol/toolchain/std-store.tgz; export PATH=/opt/b:$PATH
mkdir /tmp/h; cd /tmp/h; cat > package.blood <<P
Package { name: "h", entry: "h.main" }
P
cat > main.blood <<P
namespace h
@inline(never)
priv fn add(a: u32, b: u32) -> u32 { a + b }
pub fn main() needs { std.sys.Env } { let n = std.os.args().len().to_u32(); let _ = dbg(add(4294967290, 6 + n)) }
P
blood build h.main --emit ir -o h.ll 2>&1 | tail -5; grep -cE 'with.overflow' h.ll; blood build h.main -o h 2>&1 | tail -3; ./h; echo "host exit $?"
