#!/usr/bin/env python3
"""Build a deterministic, leakage-free YOLO train/val/test split.

This is the T07 dataset builder.  It does **not** annotate images and it does not
invent data: it consumes a directory of images + YOLO labels plus a capture
manifest, then copies (or hardlinks) them into the ``dataset/`` split layout.

Design rules (see ``dataset/ANNOTATION_GUIDE.md`` and ``dataset/manifests/README.md``):

* groups are ``batch`` values (one scene / light / specimen per batch);
* a group never spans splits, so near-duplicate frames cannot leak;
* exact duplicates (same SHA-256) are rejected anywhere in the input;
* ``--require-trigger`` rejects ``trigger=false`` rows (continuous frames);
* ``--freeze`` additionally requires 0 validation errors and ``--qc-pass``,
  otherwise the generated data card stays ``DRAFT — NOT FOR TRAINING``;
* output is byte-stable for the same input + seed (no timestamps in artifacts).

Typical use::

    python algorithm/scripts/split_dataset.py \
        --images dataset/raw/k230_ov5647/batch01/images \
        --labels dataset/raw/k230_ov5647/batch01/labels \
        --manifest dataset/raw/k230_ov5647/batch01/manifest.csv \
        --out dataset --require-trigger --freeze --qc-pass

Exit codes: 0 = built + validated; 1 = validation errors / refuse to freeze;
2 = input/build error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import random
import shutil
import sys
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from validate_dataset import validate  # noqa: E402  (same toolchain)

CLASS_NAMES: tuple[str, ...] = ("scratch", "dent", "crack", "stain")
SPLITS: tuple[str, ...] = ("train", "val", "test")
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
TRIGGER_TRUE = {"true", "1", "yes", "y", "on"}
TRIGGER_FALSE = {"false", "0", "no", "n", "off"}
K230_SOURCE = "k230_ov5647"


class BuildError(RuntimeError):
    """Input problem that must stop the build (never silently skip)."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_ratios(text: str) -> tuple[float, ...]:
    try:
        ratios = tuple(float(item.strip()) for item in text.split(","))
    except ValueError as exc:
        raise BuildError(f"--ratios must be three floats, got {text!r}") from exc
    if len(ratios) != 3 or any(value <= 0 for value in ratios):
        raise BuildError("--ratios needs three positive values (train,val,test)")
    if abs(sum(ratios) - 1.0) > 1e-6:
        raise BuildError(f"--ratios must sum to 1.0, got {sum(ratios)}")
    return ratios


def _parse_bool(value: str, where: str) -> bool:
    text = (value or "").strip().lower()
    if text in TRIGGER_TRUE:
        return True
    if text in TRIGGER_FALSE:
        return False
    raise BuildError(f"{where}: trigger must be true/false, got {value!r}")


def _iter_images(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise BuildError(f"image directory not found: {directory}")
    return sorted(
        path for path in directory.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_EXTS
    )


def load_manifest(path: Path | None) -> dict[str, dict[str, str]]:
    """Load ``file,batch,scene,trigger,...`` rows, keyed by POSIX relative path."""
    if path is None:
        return {}
    if not path.is_file():
        raise BuildError(f"manifest not found: {path}")
    rows: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise BuildError(f"manifest has no header: {path}")
        required = {"file", "batch", "scene", "trigger"}
        missing = required - {name.strip() for name in reader.fieldnames}
        if missing:
            raise BuildError(f"manifest missing columns {sorted(missing)}: {path}")
        for line_no, raw in enumerate(reader, start=2):
            row = {(key or "").strip(): (value or "").strip() for key, value in raw.items()}
            rel = row["file"].replace("\\", "/").lstrip("./")
            if not rel:
                raise BuildError(f"{path}:{line_no}: empty file column")
            if rel in rows:
                raise BuildError(f"{path}:{line_no}: duplicate manifest row for {rel}")
            for field in ("batch", "scene"):
                if not row[field]:
                    raise BuildError(f"{path}:{line_no}: empty {field} for {rel}")
            # Validate trigger early so a bad manifest fails before copying.
            _parse_bool(row["trigger"], f"{path}:{line_no}")
            rows[rel] = row
    return rows


def collect_records(
    images_dir: Path,
    labels_dir: Path,
    manifest: dict[str, dict[str, str]],
    require_trigger: bool,
    allow_missing_metadata: bool,
) -> list[dict[str, Any]]:
    """Pair images/labels, attach manifest metadata, and reject unsafe input."""
    images = _iter_images(images_dir)
    if not images:
        raise BuildError(f"no images under {images_dir}")

    by_basename: dict[str, list[str]] = {}
    for rel in manifest:
        by_basename.setdefault(Path(rel).name, []).append(rel)

    records: list[dict[str, Any]] = []
    errors: list[str] = []
    for image in images:
        rel = image.relative_to(images_dir).as_posix()
        label = labels_dir / Path(rel).with_suffix(".txt")
        if not label.is_file():
            errors.append(f"label_missing: {rel} (expected {label})")
            continue
        row = manifest.get(rel)
        if row is None:
            matches = by_basename.get(image.name, [])
            if len(matches) == 1:
                row = manifest[matches[0]]
            elif not allow_missing_metadata:
                errors.append(f"metadata_missing: {rel} has no manifest row")
                continue
            else:
                row = {}
        if not allow_missing_metadata or row:
            if not row.get("batch") or not row.get("scene") or "trigger" not in row:
                errors.append(f"metadata_incomplete: {rel}")
                continue
        trigger = _parse_bool(row["trigger"], rel) if row else False
        source = (row or {}).get("source") or K230_SOURCE
        license_name = (row or {}).get("license", "")
        url = (row or {}).get("url", "")
        if source != K230_SOURCE and (not license_name or not url):
            errors.append(
                f"license_missing: {rel} source={source!r} needs license+url"
            )
            continue
        if require_trigger and not trigger:
            errors.append(f"trigger_required: {rel} has trigger=false")
            continue
        records.append({
            "rel": rel,
            "image": image,
            "label": label,
            "sha256": sha256_file(image),
            "group": (row or {}).get("batch") or image.parent.name,
            "batch": (row or {}).get("batch", ""),
            "scene": (row or {}).get("scene", ""),
            "trigger": trigger,
            "trigger_id": (row or {}).get("trigger_id", ""),
            "source": source,
            "license": license_name,
            "url": url,
            "width": (row or {}).get("width", ""),
            "height": (row or {}).get("height", ""),
        })

    if errors:
        shown = "\n  ".join(errors[:20])
        more = "" if len(errors) <= 20 else f"\n  ... {len(errors) - 20} more"
        raise BuildError(f"{len(errors)} input error(s):\n  {shown}{more}")

    # Exact duplicates cannot be allowed: they would either leak or waste data.
    hashes: dict[str, list[str]] = {}
    for record in records:
        hashes.setdefault(record["sha256"], []).append(record["rel"])
    duplicates = {digest: paths for digest, paths in hashes.items() if len(paths) > 1}
    if duplicates:
        lines = [f"{digest[:12]}…: {paths}" for digest, paths in duplicates.items()]
        raise BuildError("duplicate images (same SHA-256):\n  " + "\n  ".join(lines))

    # A batch must describe one scene; otherwise grouping is ambiguous.
    scenes: dict[str, set[str]] = {}
    for record in records:
        if record["batch"]:
            scenes.setdefault(record["batch"], set()).add(record["scene"])
    mixed = {batch: sorted(values) for batch, values in scenes.items() if len(values) > 1}
    if mixed:
        raise BuildError(f"batch maps to multiple scenes: {mixed}")

    return records


def plan_splits(
    records: Sequence[dict[str, Any]],
    ratios: Sequence[float],
    seed: int,
) -> dict[str, list[dict[str, Any]]]:
    """Assign whole groups to splits, targeting the requested image ratios."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        groups.setdefault(str(record["group"]), []).append(record)

    group_names = sorted(groups)
    random.Random(seed).shuffle(group_names)

    total = len(records)
    targets = {split: ratio * total for split, ratio in zip(SPLITS, ratios)}
    counts = {split: 0 for split in SPLITS}
    assigned: dict[str, list[str]] = {split: [] for split in SPLITS}
    for name in group_names:
        split = max(
            SPLITS,
            key=lambda candidate: (
                (targets[candidate] - counts[candidate]) / targets[candidate],
                -SPLITS.index(candidate),
            ),
        )
        assigned[split].append(name)
        counts[split] += len(groups[name])

    # With at least three groups, do not leave val/test empty just because of
    # rounding: move the smallest group from the largest donor split.
    for split in SPLITS:
        if assigned[split]:
            continue
        donors = [candidate for candidate in SPLITS if len(assigned[candidate]) > 1]
        if not donors:
            continue
        donor = max(donors, key=lambda candidate: len(assigned[candidate]))
        moved = min(assigned[donor], key=lambda name: len(groups[name]))
        assigned[donor].remove(moved)
        assigned[split].append(moved)

    result: dict[str, list[dict[str, Any]]] = {}
    for split in SPLITS:
        result[split] = [
            record for name in sorted(assigned[split]) for record in groups[name]
        ]
        result[split].sort(key=lambda record: record["rel"])
    return result


def _clean_generated(out: Path) -> None:
    for split in SPLITS:
        for kind in ("images", "labels"):
            target = out / kind / split
            if target.exists():
                shutil.rmtree(target)
    for name in ("dataset.yaml", "stats.json", "DATA_CARD.md"):
        target = out / name
        if target.exists():
            target.unlink()
    splits_dir = out / "splits"
    if splits_dir.exists():
        shutil.rmtree(splits_dir)


def _copy_or_link(src: Path, dst: Path, mode: str) -> str:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if mode == "hardlink":
        try:
            if dst.exists():
                dst.unlink()
            os.link(src, dst)
            return "hardlink"
        except OSError:
            pass
    shutil.copy2(src, dst)
    return "copy"


def _data_card(
    split_records: dict[str, list[dict[str, Any]]],
    stats: dict[str, Any],
    frozen: bool,
    seed: int,
    ratios: Sequence[float],
    qc_note: str,
) -> str:
    total = sum(len(items) for items in split_records.values())
    sources: dict[str, int] = {}
    for records in split_records.values():
        for record in records:
            sources[record["source"]] = sources.get(record["source"], 0) + 1
    trigger_ok = all(record["trigger"] for records in split_records.values() for record in records)
    status = "FROZEN" if frozen else "DRAFT — NOT FOR TRAINING"
    lines = [
        "# 数据集数据卡（T07）",
        "",
        f"- 状态：**{status}**",
        f"- 生成命令：`split_dataset.py --seed {seed} --ratios {','.join(f'{r:g}' for r in ratios)}`",
        "- 类别：`0 scratch`、`1 dent`、`2 crack`、`3 stain`",
        f"- 图片总数：{total}；分组键：`batch`（同批次不跨 split）",
        f"- 触发采集：{'全部 trigger=true' if trigger_ok else '含非触发图片（不得冻结）'}",
        "",
        "## Split 统计",
        "",
        "| split | images | boxes | empty labels | groups |",
        "|---|---:|---:|---:|---:|",
    ]
    for split in SPLITS:
        split_stats = stats.get("splits", {}).get(split, {})
        groups = {record["group"] for record in split_records[split]}
        lines.append(
            f"| {split} | {split_stats.get('images', 0)} | {split_stats.get('boxes', 0)} | "
            f"{split_stats.get('empty_labels', 0)} | {len(groups)} |"
        )
    lines += [
        "",
        f"- 校验错误：{stats.get('error_count', 0)}；警告：{stats.get('warning_count', 0)}；"
        f"重复/泄漏组：{len(stats.get('duplicate_groups', []))}",
        f"- 标注抽查：{qc_note or '未记录'}",
        "",
        "## 来源",
        "",
        "| source | images |",
        "|---|---:|",
    ]
    for source, count in sorted(sources.items()):
        lines.append(f"| {source} | {count} |")
    lines += [
        "",
        "## 边界与声明",
        "",
        "- 本数据卡由脚本生成；`DRAFT` 状态不得用于正式训练结论或对外指标。",
        "- 只有 t36 触发采集完成、`--require-trigger --freeze --qc-pass` 通过后才可 `FROZEN`。",
        "- 图片本体不入库；标签、划分清单、manifest 与统计入库。",
        "- 测试集只评不调参；同一 SHA-256 不得跨 split。",
        "",
    ]
    return "\n".join(lines)


def build_dataset(
    images_dir: Path,
    labels_dir: Path,
    out: Path,
    manifest_path: Path | None = None,
    ratios: Sequence[float] = (0.7, 0.2, 0.1),
    seed: int = 20261124,
    require_trigger: bool = False,
    freeze: bool = False,
    qc_pass: bool = False,
    qc_note: str = "",
    copy_mode: str = "hardlink",
    overwrite: bool = False,
    allow_missing_metadata: bool = False,
) -> dict[str, Any]:
    images_dir = Path(images_dir).resolve()
    labels_dir = Path(labels_dir).resolve()
    out = Path(out).resolve()
    if not labels_dir.is_dir():
        raise BuildError(f"label directory not found: {labels_dir}")
    if out == images_dir or images_dir in out.parents or labels_dir in out.parents:
        raise BuildError("--out must not be inside the source image/label directories")
    if copy_mode not in {"hardlink", "copy"}:
        raise BuildError("--copy-mode must be hardlink or copy")
    if freeze and not qc_pass:
        raise BuildError("--freeze requires --qc-pass (5% annotation QC completed)")
    if freeze and not require_trigger:
        raise BuildError("--freeze requires --require-trigger (final data must be trigger-only)")

    manifest = load_manifest(manifest_path)
    if manifest_path is None and not allow_missing_metadata:
        raise BuildError("--manifest is required (use --allow-missing-metadata only for dry runs)")
    records = collect_records(
        images_dir, labels_dir, manifest, require_trigger, allow_missing_metadata
    )

    if out.exists() and any(out.iterdir()):
        generated = [out / "dataset.yaml", out / "stats.json", out / "DATA_CARD.md"]
        has_generated = any(path.exists() for path in generated) or any(
            (out / kind / split).exists() for kind in ("images", "labels") for split in SPLITS
        )
        if has_generated and not overwrite:
            raise BuildError(f"{out} already contains a built dataset; use --overwrite")

    split_records = plan_splits(records, ratios, seed)

    # Guard the freeze contract before touching the output.
    if freeze:
        bad = [record["rel"] for record in records if not record["trigger"]]
        if bad:
            raise BuildError(f"--freeze refused: {len(bad)} non-trigger image(s): {bad[:5]}")

    if overwrite:
        _clean_generated(out)

    for split in SPLITS:
        (out / "images" / split).mkdir(parents=True, exist_ok=True)
        (out / "labels" / split).mkdir(parents=True, exist_ok=True)

    link_modes: dict[str, int] = {}
    for split in SPLITS:
        for record in split_records[split]:
            rel = Path(record["rel"])
            image_dst = out / "images" / split / rel
            label_dst = out / "labels" / split / rel.with_suffix(".txt")
            mode = _copy_or_link(record["image"], image_dst, copy_mode)
            link_modes[mode] = link_modes.get(mode, 0) + 1
            _copy_or_link(record["label"], label_dst, "copy")

    splits_dir = out / "splits"
    splits_dir.mkdir(parents=True, exist_ok=True)
    for split in SPLITS:
        lines = [
            f"images/{split}/{record['rel']}" for record in split_records[split]
        ]
        (splits_dir / f"{split}.txt").write_text(
            "\n".join(lines) + ("\n" if lines else ""), encoding="utf-8"
        )

    assignments_path = splits_dir / "assignments.csv"
    with assignments_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([
            "split", "group", "file", "sha256", "trigger", "source",
            "batch", "scene", "width", "height",
        ])
        for split in SPLITS:
            for record in split_records[split]:
                writer.writerow([
                    split, record["group"], record["rel"], record["sha256"],
                    str(record["trigger"]).lower(), record["source"],
                    record["batch"], record["scene"], record["width"], record["height"],
                ])

    dataset_yaml = {
        "path": "dataset",
        "train": "images/train",
        "val": "images/val",
        "test": "images/test",
        "nc": len(CLASS_NAMES),
        "names": {index: name for index, name in enumerate(CLASS_NAMES)},
    }
    (out / "dataset.yaml").write_text(
        yaml.safe_dump(dataset_yaml, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )

    stats = validate(
        root=out,
        splits=SPLITS,
        class_names=list(CLASS_NAMES),
        hash_check=True,
        json_out=out / "stats.json",
    )

    build_manifest = {
        "schema": "t07-dataset-build/1",
        "classes": list(CLASS_NAMES),
        "seed": seed,
        "ratios": list(ratios),
        "group_key": "batch",
        "trigger_required": require_trigger,
        "frozen": bool(freeze),
        "source": {"images": str(images_dir), "labels": str(labels_dir),
                   "manifest": str(manifest_path) if manifest_path else None},
        "copy_modes": link_modes,
        "counts": {
            split: {
                "images": len(split_records[split]),
                "groups": len({record["group"] for record in split_records[split]}),
            } for split in SPLITS
        },
        "total_images": len(records),
        "validation": {
            "errors": stats["error_count"],
            "warnings": stats["warning_count"],
            "duplicate_groups": len(stats["duplicate_groups"]),
        },
    }
    (out / "manifests").mkdir(parents=True, exist_ok=True)
    (out / "manifests" / "build.json").write_text(
        json.dumps(build_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    if freeze:
        empty_classes = [
            name for index, name in enumerate(CLASS_NAMES)
            if stats["class_counts"].get(str(index), 0) == 0
        ]
        if empty_classes:
            raise BuildError(
                f"--freeze refused: classes without instances: {empty_classes}; "
                f"see {out / 'stats.json'}"
            )

    frozen = bool(
        freeze and require_trigger and qc_pass
        and stats["error_count"] == 0
        and all(record["trigger"] for record in records)
    )
    card = _data_card(split_records, stats, frozen, seed, ratios, qc_note)
    (out / "DATA_CARD.md").write_text(card + "\n", encoding="utf-8")

    if stats["error_count"]:
        raise BuildError(
            f"validation failed with {stats['error_count']} error(s); see {out / 'stats.json'}"
        )
    return {
        "stats": stats,
        "build": build_manifest,
        "frozen": frozen,
        "card": out / "DATA_CARD.md",
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--images", type=Path, required=True, help="source image directory")
    parser.add_argument("--labels", type=Path, required=True, help="source YOLO label directory")
    parser.add_argument("--manifest", type=Path, help="capture manifest CSV")
    parser.add_argument("--out", type=Path, required=True, help="dataset output root")
    parser.add_argument("--ratios", default="0.7,0.2,0.1", help="train,val,test ratios")
    parser.add_argument("--seed", type=int, default=20261124)
    parser.add_argument("--require-trigger", action="store_true",
                        help="reject trigger=false rows (final dataset gate)")
    parser.add_argument("--freeze", action="store_true",
                        help="mark data card FROZEN (requires --require-trigger --qc-pass)")
    parser.add_argument("--qc-pass", action="store_true",
                        help="assert the 5%% annotation QC passed")
    parser.add_argument("--qc-note", default="", help="QC record for the data card")
    parser.add_argument("--copy-mode", choices=("hardlink", "copy"), default="hardlink")
    parser.add_argument("--overwrite", action="store_true",
                        help="replace generated split/dataset.yaml/stats/DATA_CARD only")
    parser.add_argument("--allow-missing-metadata", action="store_true",
                        help="dry-run only: group by parent directory, trigger=false")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = build_dataset(
            images_dir=args.images,
            labels_dir=args.labels,
            out=args.out,
            manifest_path=args.manifest,
            ratios=_parse_ratios(args.ratios),
            seed=args.seed,
            require_trigger=args.require_trigger,
            freeze=args.freeze,
            qc_pass=args.qc_pass,
            qc_note=args.qc_note,
            copy_mode=args.copy_mode,
            overwrite=args.overwrite,
            allow_missing_metadata=args.allow_missing_metadata,
        )
    except BuildError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2

    stats = result["stats"]
    print(f"built dataset at {Path(args.out).resolve()}")
    for split in SPLITS:
        split_stats = stats["splits"].get(split, {})
        print(f"  {split:<5} images={split_stats.get('images', 0):<4} "
              f"boxes={split_stats.get('boxes', 0):<4} groups="
              f"{result['build']['counts'][split]['groups']}")
    print(f"  validation errors={stats['error_count']} warnings={stats['warning_count']}")
    print(f"  data card: {result['card']} (frozen={result['frozen']})")
    return 0 if stats["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())