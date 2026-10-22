import json, shutil
from pathlib import Path

SRC = Path("benchmark_dataset_seed7")
DST = Path("benchmark_dataset_seed7_retry")
WANT = {"inv_050"} | {f"inv_{n:03d}" for n in range(94, 101)}

DST.mkdir(exist_ok=True)
data = json.loads((SRC / "ground_truth.json").read_text())


def keep(name):
    return any(str(name).startswith(w) for w in WANT)


copied = 0
for f in SRC.rglob("*"):
    if f.is_file() and f.name != "ground_truth.json" and keep(f.name):
        shutil.copy2(f, DST / f.name)
        copied += 1

if isinstance(data, dict):
    out = {k: v for k, v in data.items() if keep(k)}
else:
    out = [
        r
        for r in data
        if keep(r.get("file") or r.get("filename") or r.get("name") or "")
    ]

(DST / "ground_truth.json").write_text(json.dumps(out, indent=2))
print("copied files:", copied, "| truth entries:", len(out))
