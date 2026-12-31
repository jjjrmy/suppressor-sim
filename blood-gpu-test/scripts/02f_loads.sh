#!/usr/bin/env bash
cd /vol/asm
cat > /tmp/p.py <<'P'
import re, sys
for f in sys.argv[1:]:
    ins, on = [], False
    for l in open(f"/tmp/{f}.s"):
        if "Function :" in l: on = "euler_stage" in l
        m = re.match(r"\s+/\*([0-9a-f]{4,})\*/\s+(.*?);", l)
        if on and m: ins.append(m[2])
    end = next(i for i, x in enumerate(ins) if re.search(r"\bEXIT\b", x) and i > len(ins) * .3)
    ld = [i for i, x in enumerate(ins) if "LDG" in x]; br = [i for i, x in enumerate(ins) if re.search(r"\bBRA\b|\bCALL", x)]
    before = [sum(b < i for b in br) for i in ld]
    groups = len(set(before)); ops = lambda k: sum(k in x for x in ins)
    print(f"{f:26} insns={len(ins)} loads={len(ld)} load_groups_split_by_branches={groups} loads_before_first_branch_after_first_load={before.count(before[0])} MUFU(rcp/rsq)={ops('MUFU')} DSETP={ops('DSETP')} main_end={end}")
P
L="euler_wrap euler_keep euler_branch euler_guard cuda_euler_nofma cuda_euler_guard_nofma clangcuda_euler_nofma"
for f in $L; do cuobjdump -sass $f.cubin > /tmp/$f.s; done; python3 -I /tmp/p.py $L
grep -n 'ld.global\|bra\|div.rn' cuda_euler_nofma.ptx | awk -F'[: \t]+' '{print $3}' | uniq -c | head -40 | tr '\n' ' '; echo; echo KEEP; grep -n 'ld.global\|bra\|div.rn' euler_keep.ptx | awk -F'[: \t]+' '{print $3}' | uniq -c | head -60 | tr '\n' ' '
