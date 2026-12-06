"""Build a 4-channel no-crack dataset for board-compatible quantization.

Classes: 0 scratch, 1 dent, 2 scratch_alt, 3 stain.
Every scratch box is duplicated into class 2, so all four output channels are
trained and the K230 postprocess keeps the same 4-class shape as the working
v4 model.  Class 2 is mapped back to scratch at output time.  No crack class.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "algorithm/artifacts/full_v8_3class_dataset"
DST = ROOT / "algorithm/artifacts/full_v8_4class_dataset"


def convert_label(text: str) -> str:
    out = []
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        cls = int(parts[0])
        rest = " ".join(parts[1:])
        if cls == 2:          # v8 stain -> board class 3
            out.append(f"3 {rest}")
        elif cls == 0:        # scratch: keep 0 and duplicate as 2
            out.append(f"0 {rest}")
            out.append(f"2 {rest}")
        elif cls == 1:
            out.append(f"1 {rest}")
        else:
            raise ValueError(f"unexpected class {cls}: {line}")
    return "\n".join(out) + ("\n" if out else "")


def main() -> int:
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST)
    for split in ("train", "val", "test"):
        for lbl in (DST / "labels" / split).glob("*.txt"):
            lbl.write_text(convert_label(lbl.read_text()), encoding="utf-8")
    data = {
        "path": str(DST),
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "names": {0: "scratch", 1: "dent", 2: "scratch_alt", 3: "stain"},
    }
    (DST / "data.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    print("WROTE", DST)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())