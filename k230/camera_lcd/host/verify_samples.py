#!/usr/bin/env python3
"""Host-side verifier for the T04 K230 sample set.

Checks, for every manifest row:
  * file exists inside --dir (no path traversal), size >= --min-bytes
  * SHA-256 matches the value the board recorded
  * Pillow opens it as JPEG and reports the manifest width x height
  * the manifest has exactly --expect rows and no duplicate names / extras

Usage (Windows, after copying /sdcard/camera_lcd/samples to the PC):
  python verify_samples.py --dir samples --expect 10
  python verify_samples.py --dir samples --manifest samples/manifest.csv --report verify.json

Exit code 0 = all checks passed, 1 = one or more checks failed, 2 = setup error.
"""

import argparse
import csv
import hashlib
import json
import os
import sys

try:
    from PIL import Image
except ImportError:
    Image = None


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def as_int(value, field, failures):
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        failures.append("manifest field %s is not an integer: %r" % (field, value))
        return None


def load_manifest(path, failures):
    with open(path, "r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)
        fields = reader.fieldnames or []
    required = ["index", "file", "width", "height", "bytes", "sha256"]
    missing = [field for field in required if field not in fields]
    if missing:
        failures.append("manifest missing columns: %s" % ", ".join(missing))
    return rows


def verify_image(path, expected_size, expected_bytes, expected_sha,
                 min_bytes, failures):
    name = os.path.basename(path)
    actual_bytes = os.path.getsize(path)
    if actual_bytes < min_bytes:
        failures.append("%s: only %d bytes (< %d)" % (name, actual_bytes, min_bytes))
    if expected_bytes is not None and actual_bytes != expected_bytes:
        failures.append("%s: size %d != manifest %d" % (name, actual_bytes, expected_bytes))

    actual_sha = sha256_file(path)
    if expected_sha:
        if actual_sha.lower() != expected_sha.lower():
            failures.append("%s: sha256 mismatch (disk %s, manifest %s)" % (
                name, actual_sha[:16], expected_sha[:16]))

    try:
        with Image.open(path) as img:
            image_format = img.format
            size = img.size
            img.verify()
    except Exception as exc:
        failures.append("%s: Pillow cannot open/verify: %r" % (name, exc))
        return {"file": name, "bytes": actual_bytes, "sha256": actual_sha,
                "status": "failed"}

    if image_format != "JPEG":
        failures.append("%s: format is %r, expected JPEG" % (name, image_format))
    if expected_size is not None and size != expected_size:
        failures.append("%s: dimensions %dx%d != manifest %dx%d" % (
            name, size[0], size[1], expected_size[0], expected_size[1]))

    ok = not any(item.startswith(name + ":") for item in failures)
    return {
        "file": name,
        "bytes": actual_bytes,
        "width": size[0],
        "height": size[1],
        "format": image_format,
        "sha256": actual_sha,
        "status": "passed" if ok else "failed",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, help="sample directory")
    parser.add_argument("--manifest", default=None, help="default: <dir>/manifest.csv")
    parser.add_argument("--expect", type=int, default=10, help="expected sample count")
    parser.add_argument("--min-bytes", type=int, default=1024, help="minimum JPEG size")
    parser.add_argument("--report", default=None, help="write JSON report here")
    parser.add_argument("--allow-extra", action="store_true",
                        help="treat unlisted JPEGs as warnings instead of failures")
    parser.add_argument("--scan", action="store_true",
                        help="no manifest: verify every *.jpg in --dir")
    args = parser.parse_args(argv)

    if Image is None:
        print("ERROR: Pillow is required: python -m pip install pillow", file=sys.stderr)
        return 2

    sample_dir = os.path.abspath(args.dir)
    if not os.path.isdir(sample_dir):
        print("ERROR: not a directory: %s" % sample_dir, file=sys.stderr)
        return 2

    manifest_path = args.manifest or os.path.join(sample_dir, "manifest.csv")
    failures = []
    warnings = []
    results = []

    if args.scan:
        names = sorted(
            name for name in os.listdir(sample_dir)
            if name.lower().endswith((".jpg", ".jpeg"))
        )
        rows = [{"file": name} for name in names]
        manifest_sha = {}
        manifest_bytes = {}
        manifest_size = {}
    else:
        if not os.path.isfile(manifest_path):
            print("ERROR: manifest not found: %s" % manifest_path, file=sys.stderr)
            return 2
        rows = load_manifest(manifest_path, failures)
        manifest_sha = {}
        manifest_bytes = {}
        manifest_size = {}
        for row in rows:
            name = (row.get("file") or "").strip()
            if not name:
                failures.append("manifest row without file: %r" % (row,))
                continue
            if os.path.basename(name) != name or "/" in name or "\\" in name:
                failures.append("manifest file is not a bare name: %r" % name)
                continue
            manifest_sha[name] = (row.get("sha256") or "").strip()
            manifest_bytes[name] = as_int(row.get("bytes"), "bytes for " + name, failures)
            width = as_int(row.get("width"), "width for " + name, failures)
            height = as_int(row.get("height"), "height for " + name, failures)
            if width and height:
                manifest_size[name] = (width, height)

    names = []
    for row in rows:
        name = (row.get("file") or "").strip()
        if not name:
            continue
        names.append(name)
        path = os.path.join(sample_dir, name)
        if not os.path.isfile(path):
            failures.append("%s: missing from sample directory" % name)
            results.append({"file": name, "status": "failed"})
            continue
        results.append(verify_image(
            path,
            manifest_size.get(name),
            manifest_bytes.get(name),
            manifest_sha.get(name),
            args.min_bytes,
            failures,
        ))

    duplicates = sorted({name for name in names if names.count(name) > 1})
    for name in duplicates:
        failures.append("%s: duplicate manifest entry" % name)

    if len(names) != args.expect:
        failures.append("expected %d samples, manifest lists %d" % (args.expect, len(names)))

    on_disk = sorted(
        name for name in os.listdir(sample_dir)
        if name.lower().endswith((".jpg", ".jpeg"))
    )
    extras = [name for name in on_disk if name not in names]
    if extras:
        message = "unlisted JPEGs in sample dir: %s" % ", ".join(extras)
        if args.allow_extra:
            warnings.append(message)
        else:
            failures.append(message)

    report = {
        "passed": not failures,
        "checked": len(results),
        "expected": args.expect,
        "directory": sample_dir,
        "manifest": None if args.scan else manifest_path,
        "failures": failures,
        "warnings": warnings,
        "files": results,
    }

    for item in results:
        print("%-4s %-44s %8s bytes  %sx%s  %s" % (
            item.get("status", "?"),
            item["file"],
            item.get("bytes", "?"),
            item.get("width", "?"),
            item.get("height", "?"),
            (item.get("sha256") or "")[:16],
        ))

    if args.report:
        with open(args.report, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")

    print("")
    print("RESULT: %s (%d/%d samples, %d failure(s), %d warning(s))" % (
        "PASS" if report["passed"] else "FAIL",
        len(results), args.expect, len(failures), len(warnings)))
    for item in failures:
        print("  FAIL: " + item)
    for item in warnings:
        print("  WARN: " + item)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())