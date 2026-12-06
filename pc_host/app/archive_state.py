"""Copy (never delete) PC host state into a timestamped archive directory.

Use before a demo or after a long run.  The production DB/JSONL are left intact;
this tool only creates a snapshot and verifies size + SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def archive(paths: list[Path], out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for src in paths:
        if not src.exists():
            rows.append({"source": str(src), "ok": False, "reason": "missing"})
            continue
        dst = out_dir / src.name
        shutil.copy2(src, dst)
        rows.append({
            "source": str(src),
            "archived": str(dst),
            "ok": dst.stat().st_size == src.stat().st_size,
            "bytes": dst.stat().st_size,
            "sha256": _sha256(dst),
        })
    manifest = out_dir / "MANIFEST.json"
    manifest.write_text(json.dumps({
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "files": rows,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"out_dir": str(out_dir), "manifest": str(manifest), "files": rows}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Archive PC host state without deleting it")
    p.add_argument("--db", default="pc_host/storage/host.db")
    p.add_argument("--jsonl", default="pc_host/storage/host.jsonl")
    p.add_argument("--alerts", default="pc_host/storage/alerts.jsonl")
    p.add_argument("--source-events", default="pc_host/storage/source_events.jsonl")
    p.add_argument("--out", default=None)
    args = p.parse_args(argv)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(args.out) if args.out else Path("pc_host/storage/archive") / stamp
    report = archive([Path(args.db), Path(args.jsonl), Path(args.alerts),
                      Path(args.source_events)], out)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if all(f.get("ok") for f in report["files"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())