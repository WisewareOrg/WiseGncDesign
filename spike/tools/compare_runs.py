"""compare_runs.py <base_runs_dir> <new_runs_dir>: every dataset of every run file, base vs new."""
import json, sys
from pathlib import Path
import h5py, numpy as np

base, new = Path(sys.argv[1]), Path(sys.argv[2])
SKIP_ATTRS = {"created_utc"}

def load(p):
    out, attrs = {}, {}
    with h5py.File(p, "r") as f:
        def visit(name, obj):
            if isinstance(obj, h5py.Dataset):
                out[name] = obj[()]
        f.visititems(visit)
        attrs = {k: f.attrs[k] for k in f.attrs}
    return out, attrs

def same(a, b):
    a, b = np.asarray(a), np.asarray(b)
    if a.dtype != b.dtype or a.shape != b.shape:
        return False
    if a.dtype.kind == "f":
        return np.array_equal(a.view(np.uint8), b.view(np.uint8))
    return np.array_equal(a, b)

totals = {"files": 0, "identical": 0, "missing": 0, "new": 0, "differ": 0}
report = []
for bp in sorted(base.rglob("run_*.h5")):
    rel = bp.relative_to(base)
    np_ = new / rel
    if not np_.exists():
        report.append(f"{rel}: run file missing in new"); continue
    totals["files"] += 1
    b, ba = load(bp); n, na = load(np_)
    for k in sorted(set(ba) | set(na)):
        if k in SKIP_ATTRS: continue
        if k not in na or k not in ba or not same(ba[k], na[k]) if not isinstance(ba.get(k), str) else ba.get(k) != na.get(k):
            report.append(f"{rel}: attr {k} differs")
    for k in sorted(set(b) | set(n)):
        if k not in n:
            totals["missing"] += 1; report.append(f"{rel}: MISSING {k}"); continue
        if k not in b:
            totals["new"] += 1; report.append(f"{rel}: NEW {k} shape {np.shape(n[k])}"); continue
        if same(b[k], n[k]):
            totals["identical"] += 1; continue
        totals["differ"] += 1
        line = f"{rel}: DIFFER {k} base {np.shape(b[k])} new {np.shape(n[k])}"
        if k.startswith(("tlm/", "tlm_t/")):
            chan = k.split("/", 1)[1]
            bt, nt = b[f"tlm_t/{chan}"], n[f"tlm_t/{chan}"]
            bv, nv = b[f"tlm/{chan}"], n[f"tlm/{chan}"]
            # last write per tag in base
            last = np.append(bt[1:] != bt[:-1], True)
            collapsed_t, collapsed_v = bt[last], bv[last]
            lost_idx = np.flatnonzero(~last)
            if same(collapsed_t, nt) and same(collapsed_v, nv):
                line += f"; new == base's last write per tag; lost {len(lost_idx)} same-tag writes at t={sorted(set(bt[lost_idx].tolist()))[:5]} values={[bv[i].tolist() if hasattr(bv[i],'tolist') else bv[i] for i in lost_idx[:3]]} kept={[collapsed_v[np.searchsorted(collapsed_t, bt[i])] for i in lost_idx[:3]]}"
            else:
                line += "; NOT explained by last-write-per-tag"
        report.append(line)
print(json.dumps(totals))
for r in report: print(r)
