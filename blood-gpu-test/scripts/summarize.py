"""Summarise the 'T <case> <variant> <round> batch <i> ms_per_step <x>' lines; batch 0 (warm-up) is dropped."""
import re
import statistics as st
import sys

rows = {}
for line in open(sys.argv[1]):
    m = re.match(r"T (\S+) (\S+) (\d) batch (\d+) ms_per_step ([\d.eE+-]+)", line)
    if m and int(m[4]) > 0:
        rows.setdefault((m[1], m[2]), {}).setdefault(m[3], []).append(float(m[5]))
for (case, v), rounds in rows.items():
    x = [t for r in rounds.values() for t in r]
    per = " ".join(f"{st.median(r):.4f}" for r in rounds.values())
    print(f"{case:9} {v:26} n={len(x):3} median={st.median(x):.4f} min={min(x):.4f} max={max(x):.4f} ms/step | medians per run: {per}")
