import time, sys
from fsw.codegen import deployment as d
from fsw.codegen.fpp_model import read
files = d.contract_files()
ts = []
for _ in range(5):
    t = time.perf_counter(); read(files); ts.append(time.perf_counter() - t)
print(sys.argv[1], len(files), "files; read s:", " ".join(f"{x:.3f}" for x in ts))
