"""Build a standard YOLO dataset layout from the frozen T07 v1 split.

The source dataset is intentionally left untouched: images and labels are
hard-linked (falling back to copy on filesystems without hard links) into
``algorithm/artifacts/t08_dataset``.  The builder verifies each image SHA-256
against ``dataset/manifests/k230_80_v1.csv`` and rejects duplicate hashes
across splits, so the train/val/test partition used by T08 is auditable.

Usage:
    python algorithm/train/prepare_dataset.py
    python algorithm/train/prepare_dataset.py --out algorithm/artifacts/t08_dataset
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path

CLASS_NAMES = ("scratch", "dent", "crack", "stain")
SPLITS = ("train", "val", "test")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    required = {"file", "class", "sha256", "width", "height", "split"}
    if not rows:
        raise SystemExit(f"empty manifest: {path}")
    missing = required - set(rows[0])
    if missing:
        raise SystemExit(f"manifest missing columns: {sorted(missing)}")
    out: dict[str, dict[str, str]] = {}
    for row in rows:
        name = row["file"]
        if name in out:
            raise SystemExit(f"duplicate manifest row: {name}")
        out[name] = row
    return out


def load_split(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        # split files use "images/<name>"
        names.append(Path(line).name)
    if len(names) != len(set(names)):
        raise SystemExit(f"duplicate names in split: {path}")
    return names


def link_or_copy(src: Path, dst: Path) -> None:
    try:
        if dst.exists():
            dst.unlink()
        dst.hardlink_to(src)
    except OSError:
        shutil.copy2(src, dst)


def prepare(root: Path, out: Path) -> dict:
    images_dir = root / "dataset/raw/k230_ov5647/v1_20261130/images"
    labels_dir = root / "dataset/raw/k230_ov5647/v1_20261130/labels"
    manifest = load_manifest(root / "dataset/manifests/k230_80_v1.csv")

    assignments: dict[str, str] = {}
    rows_by_split: dict[str, list[str]] = {}
    for split in SPLITS:
        names = load_split(root / f"dataset/splits/{split}.txt")
        rows_by_split[split] = names
        for name in names:
            if name not in manifest:
                raise SystemExit(f"{split}: {name} not in manifest")
            if name in assignments:
                raise SystemExit(f"duplicate image across splits: {name}")
            assignments[name] = split
    if len(assignments) != len(manifest):
        raise SystemExit(f"split covers {len(assignments)} of {len(manifest)} manifest images")

    # Validate hashes and build unique-hash index before writing anything.
    hash_to_names: dict[str, list[str]] = {}
    for name, row in manifest.items():
        image = images_dir / name
        if not image.is_file():
            raise SystemExit(f"missing image: {image}")
        digest = sha256_file(image)
        if digest != row["sha256"]:
            raise SystemExit(f"sha256 mismatch: {name} {digest} != {row['sha256']}")
        hash_to_names.setdefault(digest, []).append(name)
        label = labels_dir / (Path(name).stem + ".txt")
        if not label.is_file():
            raise SystemExit(f"missing label: {label}")
        if row["class"] not in CLASS_NAMES and row["class"] != "good":
            raise SystemExit(f"unknown class: {name} {row['class']}")

    cross = {h: ns for h, ns in hash_to_names.items() if len(ns) > 1}
    if cross:
        raise SystemExit(f"duplicate hashes in manifest: {cross}")
    split_by_hash = {hash_to_names[h][0]: assignments[hash_to_names[h][0]] for h in hash_to_names}
    split_hashes: dict[str, set[str]] = {s: set() for s in SPLITS}
    for h, names in hash_to_names.items():
        split_hashes[assignments[names[0]]].add(h)
    for a in SPLITS:
        for b in SPLITS:
            if a < b and split_hashes[a] & split_hashes[b]:
                raise SystemExit(f"hash leakage between {a} and {b}")

    if out.exists():
        shutil.rmtree(out)
    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True)
        (out / "labels" / split).mkdir(parents=True)

    stats: dict[str, dict[str, int]] = {}
    for split in SPLITS:
        counts = {c: 0 for c in CLASS_NAMES}
        boxes = 0
        good = 0
        for name in rows_by_split[split]:
            row = manifest[name]
            link_or_copy(images_dir / name, out / "images" / split / name)
            link_or_copy(labels_dir / (Path(name).stem + ".txt"), out / "labels" / split / (Path(name).stem + ".txt"))
            if row["class"] == "good":
                good += 1
            else:
                counts[row["class"]] += 1
            label = out / "labels" / split / (Path(name).stem + ".txt")
            boxes += sum(1 for line in label.read_text(encoding="utf-8").splitlines() if line.strip())
        stats[split] = {"images": len(rows_by_split[split]), "boxes": boxes, "good": good, **counts}

    data_yaml = out / "data.yaml"
    lines = [
        f"path: {out.as_posix()}",
        "train: images/train",
        "val: images/val",
        "test: images/test",
        "nc: 4",
        "names:",
    ]
    lines += [f"  {i}: {name}" for i, name in enumerate(CLASS_NAMES)]
    data_yaml.write_text("\n".join(lines) + "\n", encoding="utf-8")

    summary = {
        "source_manifest": str((root / "dataset/manifests/k230_80_v1.csv").relative_to(root)),
        "source_images": str(images_dir.relative_to(root)),
        "output": str(out),
        "classes": list(CLASS_NAMES),
        "splits": stats,
        "total_images": sum(v["images"] for v in stats.values()),
        "total_boxes": sum(v["boxes"] for v in stats.values()),
        "unique_hashes": len(hash_to_names),
        "cross_split_hash_count": 0,
        "note": "Hard-linked staging copy; source dataset unchanged.",
    }
    (out / "dataset_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    root = args.root.resolve()
    out = (args.out or root / "algorithm/artifacts/t08_dataset").resolve()
    if root / "dataset" not in out.parents and out != root / "dataset":
        pass
    elif out == root / "dataset" or (root / "dataset") in out.parents:
        raise SystemExit("refusing to write staging dataset inside dataset/")
    summary = prepare(root, out)
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()